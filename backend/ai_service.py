"""Provider-agnostic AI service module for NexusMind v1.0.

Keeps all external AI API communication completely separate from FastAPI routes.
Supports:
- `gemini`: Native Google Gemini REST API (default)
- `openai`: OpenAI Chat Completions API
- `openai_compatible`: Any OpenAI-compatible provider (Groq, OpenRouter, Ollama, etc.)
"""

from __future__ import annotations

import asyncio
import base64
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from backend.config import Settings, get_settings
from backend.exceptions import (
    AIServiceAuthError,
    AIServiceNotConfiguredError,
    AIServiceRateLimitError,
    AIServiceTimeoutError,
    AIServiceUnavailableError,
)

logger = logging.getLogger("nexusmind.ai")

DEFAULT_OPENAI_BASE_URL = "https://api.openai.com/v1"
DEFAULT_GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_UPLOAD_BASE_URL = "https://generativelanguage.googleapis.com/upload/v1beta"
GEMINI_INLINE_MAX_BYTES = 10 * 1024 * 1024  # 10 MB inline limit before using Files API


@dataclass(frozen=True)
class MediaAttachment:
    """In-memory media payload passed to an AI provider."""

    data: bytes
    mime_type: str
    media_type: str  # "image" or "video"
    filename: str = "attachment"


@dataclass(frozen=True)
class ChatTurn:
    """Normalized conversation turn passed to any AI provider."""

    role: str  # "user" or "assistant"
    content: str
    attachments: tuple[MediaAttachment, ...] = ()


@dataclass(frozen=True)
class AIResult:
    """Normalized response returned by any AI provider."""

    content: str
    provider: str
    model: str


class BaseAIProvider(ABC):
    """Abstract base class so future providers can be plugged in easily."""

    provider_name: str

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.ai_model

    @abstractmethod
    async def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatTurn],
    ) -> AIResult:
        """Generate an assistant response for the given conversation turns."""

    def _ensure_configured(self) -> str:
        api_key = self.settings.get_api_key()
        if not api_key or api_key.lower().startswith("your_"):
            raise AIServiceNotConfiguredError(
                "AI API key is not configured yet. Add your AI_API_KEY to the .env file "
                "and restart the NexusMind server."
            )
        return api_key

    def _extract_error_message(self, response: httpx.Response) -> str:
        """Safely pull a short error message from a provider JSON error body."""
        try:
            body = response.json()
        except ValueError:
            return ""
        error_obj = body.get("error") if isinstance(body, dict) else None
        if isinstance(error_obj, dict):
            msg = error_obj.get("message")
            if isinstance(msg, str) and msg.strip():
                return msg.strip()[:240]
        return ""

    def _handle_http_status(self, response: httpx.Response) -> None:
        code = response.status_code
        provider_msg = self._extract_error_message(response)
        lower_msg = provider_msg.lower()

        if code in (401, 403) or (
            code == 400
            and ("api key not valid" in lower_msg or "api_key_invalid" in lower_msg or "invalid api key" in lower_msg)
        ):
            logger.warning("AI provider %s rejected credentials (HTTP %d).", self.provider_name, code)
            raise AIServiceAuthError(
                f"Your {self.provider_name} API key is invalid or does not match AI_PROVIDER={self.provider_name}. "
                "Please double-check AI_API_KEY in your .env file."
            )
        if code == 429:
            logger.warning("AI provider %s rate limited the request.", self.provider_name)
            raise AIServiceRateLimitError(
                "The AI service rate limit was reached. Please wait a moment and try again."
            )
        if code == 404:
            logger.warning(
                "AI provider %s returned HTTP 404 for model %s.", self.provider_name, self.model
            )
            raise AIServiceUnavailableError(
                f"The configured model '{self.model}' was not found on {self.provider_name}. "
                "Check AI_MODEL and AI_BASE_URL in your .env file."
            )
        if code == 400 and provider_msg:
            logger.warning("AI provider %s returned HTTP 400: %s", self.provider_name, provider_msg)
            raise AIServiceUnavailableError(
                f"The {self.provider_name} service rejected the request (HTTP 400): {provider_msg}"
            )
        if code >= 400:
            # Avoid logging full response bodies that could echo request metadata
            logger.warning("AI provider %s returned HTTP %d.", self.provider_name, code)
            raise AIServiceUnavailableError(
                f"The {self.provider_name} service returned an error (HTTP {code}). "
                "Please try again shortly."
            )


class GeminiProvider(BaseAIProvider):
    """Google Gemini native REST API provider with image & video support."""

    provider_name = "gemini"

    async def _upload_via_files_api(
        self,
        *,
        client: httpx.AsyncClient,
        api_key: str,
        attachment: MediaAttachment,
    ) -> dict[str, str]:
        """Upload larger videos via Gemini resumable Files API and wait until ACTIVE."""
        start_url = f"{GEMINI_UPLOAD_BASE_URL}/files"
        start_headers = {
            "x-goog-api-key": api_key,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(len(attachment.data)),
            "X-Goog-Upload-Header-Content-Type": attachment.mime_type,
            "Content-Type": "application/json",
        }
        start_resp = await client.post(
            start_url,
            headers=start_headers,
            json={"file": {"display_name": attachment.filename}},
        )
        self._handle_http_status(start_resp)

        upload_url = start_resp.headers.get("x-goog-upload-url")
        if not upload_url:
            raise AIServiceUnavailableError(
                "Could not initiate video upload to the Gemini service."
            )

        upload_headers = {
            "Content-Length": str(len(attachment.data)),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        }
        upload_resp = await client.post(
            upload_url,
            headers=upload_headers,
            content=attachment.data,
        )
        self._handle_http_status(upload_resp)

        file_info = (upload_resp.json() or {}).get("file") or {}
        file_name = file_info.get("name", "")
        file_uri = file_info.get("uri", "")
        state = file_info.get("state", "ACTIVE")

        if not file_uri:
            raise AIServiceUnavailableError(
                "The Gemini service did not return a valid uploaded file reference."
            )

        base_url = (self.settings.ai_base_url or DEFAULT_GEMINI_BASE_URL).rstrip("/")
        # Poll briefly while video is being processed server-side
        poll_headers = {"x-goog-api-key": api_key}
        attempts = 0
        while state == "PROCESSING" and file_name and attempts < 30:
            await asyncio.sleep(2)
            attempts += 1
            poll_resp = await client.get(f"{base_url}/{file_name}", headers=poll_headers)
            self._handle_http_status(poll_resp)
            poll_data = poll_resp.json() or {}
            state = poll_data.get("state", state)
            file_uri = poll_data.get("uri", file_uri)

        if state == "FAILED":
            raise AIServiceUnavailableError(
                "The Gemini service failed to process this video. Try a shorter MP4/WEBM clip."
            )
        if state == "PROCESSING":
            raise AIServiceTimeoutError(
                "Video processing took too long. Please try a shorter video clip."
            )

        return {"name": file_name, "uri": file_uri, "mime_type": attachment.mime_type}

    async def _delete_uploaded_file(
        self,
        *,
        client: httpx.AsyncClient,
        api_key: str,
        file_name: str,
    ) -> None:
        if not file_name:
            return
        try:
            base_url = (self.settings.ai_base_url or DEFAULT_GEMINI_BASE_URL).rstrip("/")
            await client.delete(f"{base_url}/{file_name}", headers={"x-goog-api-key": api_key})
        except Exception as exc:
            logger.warning("Best-effort cleanup of Gemini temp file failed: %s", type(exc).__name__)

    async def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatTurn],
    ) -> AIResult:
        api_key = self._ensure_configured()
        base_url = (self.settings.ai_base_url or DEFAULT_GEMINI_BASE_URL).rstrip("/")
        url = f"{base_url}/models/{self.model}:generateContent"

        # Pass API key in header rather than URL query string to avoid log leakage
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        has_large_media = any(
            len(att.data) > GEMINI_INLINE_MAX_BYTES
            for turn in messages
            for att in turn.attachments
        )
        timeout_seconds = max(self.settings.ai_timeout_seconds, 90.0) if has_large_media else self.settings.ai_timeout_seconds
        uploaded_file_names: list[str] = []

        try:
            async with httpx.AsyncClient(timeout=timeout_seconds) as client:
                contents = []
                for turn in messages:
                    parts: list[dict[str, object]] = []
                    if turn.content:
                        parts.append({"text": turn.content})
                    for att in turn.attachments:
                        if len(att.data) > GEMINI_INLINE_MAX_BYTES:
                            uploaded = await self._upload_via_files_api(
                                client=client,
                                api_key=api_key,
                                attachment=att,
                            )
                            uploaded_file_names.append(uploaded["name"])
                            parts.append(
                                {
                                    "fileData": {
                                        "mimeType": uploaded["mime_type"],
                                        "fileUri": uploaded["uri"],
                                    }
                                }
                            )
                        else:
                            encoded = base64.b64encode(att.data).decode("ascii")
                            parts.append(
                                {
                                    "inlineData": {
                                        "mimeType": att.mime_type,
                                        "data": encoded,
                                    }
                                }
                            )
                    if not parts:
                        parts.append({"text": ""})
                    contents.append(
                        {
                            "role": "model" if turn.role == "assistant" else "user",
                            "parts": parts,
                        }
                    )

                payload = {
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "generationConfig": {
                        "temperature": self.settings.ai_temperature,
                        "maxOutputTokens": self.settings.ai_max_tokens,
                    },
                }

                try:
                    response = await client.post(url, json=payload, headers=headers)
                finally:
                    for file_name in uploaded_file_names:
                        await self._delete_uploaded_file(
                            client=client,
                            api_key=api_key,
                            file_name=file_name,
                        )
        except httpx.TimeoutException as exc:
            logger.warning("Gemini request timed out after %ss.", timeout_seconds)
            raise AIServiceTimeoutError(
                "The AI service took too long to respond. Please try again."
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("Network error connecting to Gemini: %s", type(exc).__name__)
            raise AIServiceUnavailableError(
                "Could not connect to the AI service. Check your internet connection and try again."
            ) from exc

        self._handle_http_status(response)

        try:
            data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                block_reason = (data.get("promptFeedback") or {}).get("blockReason")
                if block_reason:
                    raise AIServiceUnavailableError(
                        "The AI model could not answer this prompt due to safety filters. "
                        "Please rephrase your question."
                    )
                raise AIServiceUnavailableError(
                    "The AI service returned an empty response. Please try again."
                )

            parts = (candidates[0].get("content") or {}).get("parts") or []
            text_chunks = [part.get("text", "") for part in parts if isinstance(part, dict)]
            reply_text = "".join(text_chunks).strip()
            if not reply_text:
                raise AIServiceUnavailableError(
                    "The AI service returned an empty reply. Please try again."
                )
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            logger.warning("Unexpected Gemini response format: %s", type(exc).__name__)
            raise AIServiceUnavailableError(
                "Received an unexpected response format from the AI service."
            ) from exc

        return AIResult(content=reply_text, provider=self.provider_name, model=self.model)


class OpenAICompatibleProvider(BaseAIProvider):
    """OpenAI Chat Completions API and compatible services (Groq, OpenRouter, Ollama, etc.)."""

    def __init__(self, settings: Settings, provider_name: str = "openai") -> None:
        super().__init__(settings)
        self.provider_name = provider_name

    async def generate_reply(
        self,
        *,
        system_prompt: str,
        messages: list[ChatTurn],
    ) -> AIResult:
        api_key = self._ensure_configured()
        base_url = (self.settings.ai_base_url or DEFAULT_OPENAI_BASE_URL).rstrip("/")
        url = f"{base_url}/chat/completions"

        formatted_messages: list[dict[str, object]] = [{"role": "system", "content": system_prompt}]
        for turn in messages:
            if turn.attachments:
                content_parts: list[dict[str, object]] = []
                if turn.content:
                    content_parts.append({"type": "text", "text": turn.content})
                for att in turn.attachments:
                    if att.media_type == "video":
                        raise AIServiceUnavailableError(
                            f"Video understanding is not supported with AI_PROVIDER={self.provider_name}. "
                            "Switch AI_PROVIDER=gemini in your .env file to analyze videos."
                        )
                    encoded = base64.b64encode(att.data).decode("ascii")
                    content_parts.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:{att.mime_type};base64,{encoded}"},
                        }
                    )
                formatted_messages.append({"role": turn.role, "content": content_parts})
            else:
                formatted_messages.append({"role": turn.role, "content": turn.content})

        payload = {
            "model": self.model,
            "messages": formatted_messages,
            "temperature": self.settings.ai_temperature,
            "max_tokens": self.settings.ai_max_tokens,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.ai_timeout_seconds) as client:
                response = await client.post(url, json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            logger.warning(
                "%s request timed out after %ss.", self.provider_name, self.settings.ai_timeout_seconds
            )
            raise AIServiceTimeoutError(
                "The AI service took too long to respond. Please try again."
            ) from exc
        except httpx.RequestError as exc:
            logger.warning("Network error connecting to %s: %s", self.provider_name, type(exc).__name__)
            raise AIServiceUnavailableError(
                "Could not connect to the AI service. Check your internet connection and try again."
            ) from exc

        self._handle_http_status(response)

        try:
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise AIServiceUnavailableError(
                    "The AI service returned an empty response. Please try again."
                )
            content = (choices[0].get("message") or {}).get("content", "")
            reply_text = content.strip() if isinstance(content, str) else ""
            if not reply_text:
                raise AIServiceUnavailableError(
                    "The AI service returned an empty reply. Please try again."
                )
        except (ValueError, KeyError, TypeError, IndexError) as exc:
            logger.warning(
                "Unexpected %s response format: %s", self.provider_name, type(exc).__name__
            )
            raise AIServiceUnavailableError(
                "Received an unexpected response format from the AI service."
            ) from exc

        return AIResult(content=reply_text, provider=self.provider_name, model=self.model)


def create_ai_provider(settings: Settings | None = None) -> BaseAIProvider:
    """Factory that builds the configured AI provider."""
    cfg = settings or get_settings()
    if cfg.ai_provider == "gemini":
        return GeminiProvider(cfg)
    if cfg.ai_provider == "openai":
        return OpenAICompatibleProvider(cfg, provider_name="openai")
    return OpenAICompatibleProvider(cfg, provider_name="openai_compatible")


def get_ai_service() -> BaseAIProvider:
    """FastAPI dependency returning the active AI provider instance."""
    return create_ai_provider(get_settings())

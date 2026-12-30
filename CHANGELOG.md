# Changelog

All notable changes to **NexusMind** will be documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-12-30

### Added
- **Photo & Video Understanding:** Upload photos (`JPG`, `PNG`, `WEBP`, `GIF`, up to 10 MB) and videos (`MP4`, `WEBM`, `MOV`, up to 25 MB) via the paperclip button, drag-and-drop, or clipboard paste (`Ctrl+V`).
- Users can upload a photo or video **without typing a message** — NexusMind automatically asks for a clear explanation in the selected/detected language (English, Hindi, or Gujarati).
- New `POST /api/chat/multimodal` and `GET /api/attachments/{attachment_id}` endpoints plus `attachments` SQLAlchemy table (non-breaking upgrade for existing SQLite databases).
- Gemini Files API resumable upload support for larger videos (> 10 MB) with automatic temporary remote cleanup, and inline base64 support for images and smaller clips.
- Image lightbox zoom preview, playable inline videos in chat history, and automatic file cleanup on conversation deletion.
- **Voice Input (Speech-to-Text):** Microphone button in the message bar powered by the browser Web Speech API supporting English, Hindi (`hi-IN`), and Gujarati (`gu-IN`) with live transcript and recording indicator.
- **Voice Output (Read Aloud):** **Listen / Stop** button on every assistant reply using Web Speech Synthesis, stripping Markdown symbols for natural speech playback.

## [1.0.0] - 2026-12-30

### Added
- Initial foundation release of **NexusMind v1.0.0** (Multilingual AI Assistant Web Application).
- Modular **FastAPI** backend with clean separation across configuration, database, ORM models, Pydantic v2 schemas, language detection, AI provider service, chat orchestration, error handling, and rate limiting.
- Provider-agnostic AI integration supporting **Google Gemini**, **OpenAI**, and any **OpenAI-compatible** endpoint (Groq, OpenRouter, Ollama, etc.) via environment variables.
- Multilingual support for **English**, **Hindi (हिन्दी)**, and **Gujarati (ગુજરાતી)** with automatic Unicode script detection, manual language selector, and smooth mid-conversation language switching.
- **SQLAlchemy 2.0** database layer using **SQLite** locally (`data/nexusmind.db`), ready for **PostgreSQL** migration via `DATABASE_URL`.
- Complete chat history management: create, save, list, reopen, and delete conversations with automatic titles, timestamps, and preserved conversation context.
- REST API endpoints: `GET /api/health`, `POST /api/chat`, `POST /api/chats`, `GET /api/chats`, `GET /api/chats/{conversation_id}`, `GET /api/chats/{conversation_id}/messages`, `DELETE /api/chats/{conversation_id}`.
- Security foundations: secret redacting logs, `SecretStr` API key handling, strict input validation, sliding-window rate limiting, HTTP timeouts, XSS-safe Markdown rendering, and security headers.
- Premium responsive web UI (HTML5, CSS3, Vanilla JS) featuring NexusMind branding, custom SVG logo, dark navy/purple default theme, light theme option, safe Markdown & code-block rendering with copy buttons, retry on failed requests, typing indicator, and custom delete confirmation modal.
- Automated `pytest` test suite with isolated SQLite test database, mocked AI provider tests, and optional live API integration test (`RUN_LIVE_AI_TESTS=1`).
- Documentation (`README.md`, `CHANGELOG.md`, `.env.example`, `.gitignore`) prepared for GitHub v1.0.0 release.

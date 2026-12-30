"""Multilingual detection and system prompt builder for NexusMind v1.0.

Supports English (en), Hindi (hi), and Gujarati (gu), with full Unicode script
detection and seamless context preservation when switching languages mid-chat.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.schemas import DetectedLanguage, LanguageCode

LANGUAGE_NAMES: dict[DetectedLanguage, str] = {
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "gu": "Gujarati (ગુજરાતી)",
}

# Common Romanized Hindi & Gujarati words used when users type in Latin script.
_ROMAN_HINDI_HINTS = {
    "kya", "hai", "hain", "kaise", "kaisa", "kaisi", "kyu", "kyun",
    "mujhe", "mera", "meri", "mere", "aap", "tum", "hum", "nahi",
    "batao", "bataye", "samjhao", "samjhaiye", "kaun", "kahan", "kab",
    "bahut", "achha", "accha", "theek", "namaste", "dhanyawad", "shukriya",
    "karo", "karen", "karna", "hota", "hoti", "chahiye", "mein", "par",
}

_ROMAN_GUJARATI_HINTS = {
    "kem", "chho", "cho", "chhe", "che", "shu", "su", "suu", "mare",
    "mane", "tame", "tamne", "amne", "hu", "aaje", "kale", "nathi",
    "saru", "sarasi", "majama", "aavo", "samjavo", "kaho", "kyare",
    "kyan", "kone", "etle", "pan", "bahu", "aavjo", "aabhar", "namaskar",
}


@dataclass(frozen=True)
class LanguageResolution:
    language: DetectedLanguage
    was_auto_detected: bool


def detect_language_from_text(text: str, fallback: DetectedLanguage = "en") -> DetectedLanguage:
    """Detect English, Hindi, or Gujarati from Unicode script or common phrasing."""
    if not text or not text.strip():
        return fallback

    devanagari_count = 0
    gujarati_count = 0
    latin_count = 0

    for char in text:
        code = ord(char)
        if 0x0900 <= code <= 0x097F:
            devanagari_count += 1
        elif 0x0A80 <= code <= 0x0AFF:
            gujarati_count += 1
        elif ("A" <= char <= "Z") or ("a" <= char <= "z"):
            latin_count += 1

    # Native script detection takes highest priority
    if gujarati_count > 0 and gujarati_count >= devanagari_count:
        return "gu"
    if devanagari_count > 0:
        return "hi"

    # Light heuristic for Romanized Hindi / Gujarati (only when strong signal)
    if latin_count > 0:
        tokens = [
            tok.strip(".,!?;:\"'()[]{}").lower()
            for tok in text.split()
        ]
        token_set = set(tokens)
        gu_hits = len(token_set & _ROMAN_GUJARATI_HINTS)
        hi_hits = len(token_set & _ROMAN_HINDI_HINTS)

        if gu_hits >= 2 and gu_hits > hi_hits:
            return "gu"
        if hi_hits >= 2 and hi_hits > gu_hits:
            return "hi"

    return fallback


def resolve_language(
    text: str,
    selected_language: LanguageCode = "auto",
) -> LanguageResolution:
    """Resolve which language NexusMind should reply in."""
    if selected_language in ("en", "hi", "gu"):
        return LanguageResolution(language=selected_language, was_auto_detected=False)

    detected = detect_language_from_text(text, fallback="en")
    return LanguageResolution(language=detected, was_auto_detected=True)


def build_system_prompt(resolution: LanguageResolution) -> str:
    """Construct the NexusMind v1.0 system instruction tailored to the user language."""
    lang_name = LANGUAGE_NAMES[resolution.language]

    if resolution.was_auto_detected:
        language_rule = (
            f"The user's message appears to be in {lang_name}. "
            "Always reply in the exact same language and natural script used in the user's latest message "
            "(English, Hindi in Devanagari script, or Gujarati in Gujarati script). "
            "If the user switches languages mid-conversation, smoothly switch your reply language "
            "while maintaining full context from earlier messages."
        )
    else:
        script_note = {
            "en": "clear, natural English",
            "hi": "natural Hindi written in Devanagari script (हिन्दी)",
            "gu": "natural Gujarati written in Gujarati script (ગુજરાતી)",
        }[resolution.language]
        language_rule = (
            f"The user has explicitly selected {lang_name}. "
            f"Reply in {script_note}, even if the user writes their question in another language "
            "(keep code snippets, technical identifiers, and proper nouns accurate)."
        )

    return (
        "You are NexusMind (v1.0.0), a helpful, intelligent, multilingual AI assistant.\n\n"
        "Core guidelines:\n"
        "1. Answer questions clearly, accurately, and practically across general knowledge, "
        "education, science, mathematics, technology, and everyday topics.\n"
        "2. Explain difficult ideas in simple, easy-to-understand language, especially for learners "
        "and users who are more comfortable in their native language.\n"
        "3. Use clean Markdown structure (headings, bullet lists, numbered steps, tables, or fenced "
        "code blocks with language tags) when it makes the answer easier to read.\n"
        "4. Maintain awareness of the full conversation history so follow-up questions feel natural.\n"
        "5. Be honest: if you are unsure or do not know something, clearly say so instead of guessing.\n"
        "6. Never pretend to have performed web searches, file reading, or code execution.\n\n"
        f"Language instruction:\n{language_rule}"
    )

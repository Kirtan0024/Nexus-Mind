"""Tests for English, Hindi, and Gujarati detection and prompt generation."""

from __future__ import annotations

from backend.language import build_system_prompt, detect_language_from_text, resolve_language


def test_detects_english_text() -> None:
    assert detect_language_from_text("Explain gravity in simple words.") == "en"


def test_detects_hindi_devanagari_script() -> None:
    assert detect_language_from_text("कृपया मुझे विज्ञान के बारे में बताइए।") == "hi"


def test_detects_gujarati_script() -> None:
    assert detect_language_from_text("મને ગુજરાતીમાં સરળ સમજ આપો.") == "gu"


def test_detects_romanized_hindi_and_gujarati() -> None:
    assert detect_language_from_text("Python kya hai aur kaise sikhe") == "hi"
    assert detect_language_from_text("Tame kem chho aaje?") == "gu"


def test_manual_language_selection_overrides_detection() -> None:
    resolution = resolve_language("Explain photosynthesis", selected_language="gu")
    assert resolution.language == "gu"
    assert resolution.was_auto_detected is False
    prompt = build_system_prompt(resolution)
    assert "Gujarati" in prompt
    assert "ગુજરાતી" in prompt


def test_auto_mode_instructs_mid_chat_language_switching() -> None:
    resolution = resolve_language("नमस्ते, आप कैसे हैं?", selected_language="auto")
    assert resolution.language == "hi"
    assert resolution.was_auto_detected is True
    prompt = build_system_prompt(resolution)
    assert "Devanagari" in prompt
    assert "switches languages mid-conversation" in prompt

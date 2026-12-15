"""Modelos da API Gemini usados para texto e voz ao vivo."""
# Gemini 3.7 Flash was removed from Google's current stable model list. Keep
# the newest repository-supported Flash first and retain 3.6 as compatibility
# fallback until the next deliberate model migration.
TEXT_MODELS = ("gemini-3.8-flash", "gemini-3.6-flash")
LIVE_MODEL = "gemini-3.8-live"


def text_model_chain(primary: str | None = None) -> list[str]:
    if primary not in TEXT_MODELS:
        return list(TEXT_MODELS)
    return [primary, *(model for model in TEXT_MODELS if model != primary)]

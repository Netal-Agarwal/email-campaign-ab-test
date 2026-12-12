"""Small provider-agnostic wrapper around the LLM APIs.

Choose the provider with LLM_PROVIDER in .env ("gemini" default, or "groq").
Model names come from src/config.py (overridable in .env), never hard-coded
in the calling code. If the chosen provider has no API key, LLMNotConfigured
is raised so the caller can use the template fallback instead.
"""

import os

from config import GEMINI_MODEL, GROQ_MODEL, LLM_PROVIDER


class LLMNotConfigured(Exception):
    """No API key for the chosen provider."""


def _gemini(system: str, user: str) -> str:
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise LLMNotConfigured("GEMINI_API_KEY is not set")
    from google import genai  # imported here so the package is only needed when used

    client = genai.Client(api_key=key)
    # Current google-genai docs use the Interactions API. Newer Gemini models
    # ignore temperature, so we don't send it.
    interaction = client.interactions.create(
        model=GEMINI_MODEL, system_instruction=system, input=user)
    return interaction.output_text


def _groq(system: str, user: str) -> str:
    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise LLMNotConfigured("GROQ_API_KEY is not set")
    from groq import Groq

    client = Groq(api_key=key)
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
    )
    return response.choices[0].message.content


PROVIDERS = {"gemini": (_gemini, GEMINI_MODEL), "groq": (_groq, GROQ_MODEL)}


def generate(system: str, user: str) -> dict:
    """Send one prompt; return the text plus which provider/model wrote it."""
    if LLM_PROVIDER not in PROVIDERS:
        raise ValueError(f"LLM_PROVIDER must be one of {list(PROVIDERS)}, got '{LLM_PROVIDER}'")
    call, model = PROVIDERS[LLM_PROVIDER]
    text = call(system, user)
    if not text or not text.strip():
        raise RuntimeError(f"{LLM_PROVIDER} returned an empty response")
    return {"text": text.strip(), "provider": LLM_PROVIDER, "model": model}

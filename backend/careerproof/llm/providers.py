"""Optional LLM providers.

The baseline pipeline never needs a model. When one is configured, it is
used for a single, narrow job: proposing job requirements that the skill
lexicon missed. It never sees the CV and never judges evidence.

Keys come only from environment variables and stay on the server.
"""

from __future__ import annotations

import json
from typing import Any, Protocol

from ..config import Settings


class LLMError(Exception):
    """The provider could not return a usable answer."""


class LLMProvider(Protocol):
    name: str
    model: str

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        """Return a JSON object that matches ``schema``, or raise LLMError."""
        ...


DEFAULT_ANTHROPIC_MODEL = "claude-opus-5-5"


class AnthropicProvider:
    """Claude through the official Anthropic SDK, with a JSON-schema response format."""

    name = "anthropic"

    def __init__(self, api_key: str, model: str = "", timeout: float = 45.0):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise LLMError("The 'anthropic' package is not installed.") from exc
        self._anthropic = anthropic
        self.model = model or DEFAULT_ANTHROPIC_MODEL
        self._client = anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=1)

    def complete_json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        anthropic = self._anthropic
        try:
            response = self._client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
                # Re-run on the server's default fallback model if the request is declined.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.AuthenticationError as exc:
            raise LLMError("the API key was rejected") from exc
        except anthropic.PermissionDeniedError as exc:
            raise LLMError("the API key lacks permission for this model") from exc
        except anthropic.NotFoundError as exc:
            raise LLMError(f"model '{self.model}' was not found") from exc
        except anthropic.RateLimitError as exc:
            raise LLMError("the provider's rate limit was reached") from exc
        except anthropic.APITimeoutError as exc:
            raise LLMError("the request timed out") from exc
        except anthropic.APIStatusError as exc:
            raise LLMError(f"the provider returned HTTP {exc.status_code}") from exc
        except anthropic.APIConnectionError as exc:
            raise LLMError("the provider could not be reached") from exc

        if response.stop_reason == "refusal":
            raise LLMError("the model declined the request")
        if response.stop_reason == "max_tokens":
            raise LLMError("the response was cut off")
        text = next((b.text for b in response.content if getattr(b, "type", "") == "text"), None)
        if not text:
            raise LLMError("the response contained no text")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("the response was not valid JSON") from exc
        if not isinstance(data, dict):
            raise LLMError("the response was not a JSON object")
        return data


def provider_status(settings: Settings) -> dict[str, Any]:
    """What the health endpoint reports. Never includes the key itself."""
    if settings.llm_provider != "anthropic":
        return {"configured": False, "provider": None, "reason": "CAREERPROOF_LLM_PROVIDER is not set to 'anthropic'"}
    if not settings.anthropic_api_key:
        return {"configured": False, "provider": "anthropic", "reason": "ANTHROPIC_API_KEY is not set"}
    return {"configured": True, "provider": "anthropic", "model": settings.llm_model or DEFAULT_ANTHROPIC_MODEL}


def build_provider(settings: Settings) -> LLMProvider | None:
    if not provider_status(settings)["configured"]:
        return None
    return AnthropicProvider(settings.anthropic_api_key, settings.llm_model, settings.llm_timeout_seconds)

"""Claude via the official Anthropic SDK (implements ports.LLMClient; decision D15).

The only provider-specific file for the LLM. Another provider = another small class with the same
`complete_json` method, registered in app/bootstrap.py.
- Structured outputs: the reply is JSON valid against the judge's schema.
- Adaptive thinking is always on for this model; `effort` sets its depth (default here "high": the
  judgement quality matters more than the cost of one call per class).
- Server-side refusal fallback is enabled, so a safety decline is answered by another model instead of
  failing the run.
"""

from __future__ import annotations

import json

import anthropic

from app.application.ports import LLMError

FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicJsonClient:
    def __init__(
        self,
        api_key: str,
        model: str = "claude-opus-5-5",
        effort: str = "high",
        max_tokens: int = 16000,
        timeout_seconds: float = 600.0,
        sdk: anthropic.Anthropic | None = None,
    ) -> None:
        self._sdk = sdk or anthropic.Anthropic(api_key=api_key, timeout=timeout_seconds, max_retries=2)
        self._model, self._effort, self._max_tokens = model, effort, max_tokens
        self.last_usage: dict[str, int] = {}

    def complete_json(self, system: str, user: str, schema: dict) -> dict:
        try:
            response = self._sdk.beta.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self._effort, "format": {"type": "json_schema", "schema": schema}},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except anthropic.APIConnectionError as err:
            raise LLMError("could not reach the LLM service") from err
        except anthropic.RateLimitError as err:
            raise LLMError("the LLM service is rate limited; try again later") from err
        except anthropic.APIStatusError as err:
            raise LLMError(f"the LLM service returned an error (HTTP {err.status_code})") from err

        usage = getattr(response, "usage", None)
        self.last_usage = {
            "input_tokens": getattr(usage, "input_tokens", 0) or 0,
            "output_tokens": getattr(usage, "output_tokens", 0) or 0,
        }
        if response.stop_reason == "refusal":
            raise LLMError("the LLM declined to judge this transcript")
        if response.stop_reason == "max_tokens":
            raise LLMError("the LLM reply was cut off")
        text = next((b.text for b in response.content if b.type == "text"), None)
        if not text:
            raise LLMError("the LLM returned no answer")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as err:
            raise LLMError("the LLM returned invalid JSON") from err
        if not isinstance(data, dict):
            raise LLMError("the LLM returned an unexpected format")
        return data

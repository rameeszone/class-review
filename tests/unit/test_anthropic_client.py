"""The Anthropic adapter with a stubbed SDK object: checks the request shape and reply handling.
No network, no API key, no cost."""

import json
from types import SimpleNamespace

import pytest

from app.adapters.llm.anthropic_client import FALLBACK_BETA, AnthropicJsonClient
from app.application.ports import LLMError
from app.bootstrap import build_llm_client
from app.config import Settings


class StubSdk:
    def __init__(self, stop_reason="end_turn", text='{"criteria": []}'):
        self.kwargs = None
        reply = SimpleNamespace(stop_reason=stop_reason,
                                content=[SimpleNamespace(type="text", text=text)],
                                usage=SimpleNamespace(input_tokens=1200, output_tokens=300))

        def create(**kwargs):
            self.kwargs = kwargs
            return reply

        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


def test_request_uses_schema_effort_and_refusal_fallback():
    sdk = StubSdk()
    client = AnthropicJsonClient("unused", model="claude-opus-5-5", effort="high", sdk=sdk)
    schema = {"type": "object"}
    assert client.complete_json("sys", "user", schema) == {"criteria": []}
    k = sdk.kwargs
    assert k["model"] == "claude-opus-5-5" and k["system"] == "sys"
    assert k["output_config"] == {"effort": "high", "format": {"type": "json_schema", "schema": schema}}
    assert k["betas"] == [FALLBACK_BETA] and k["fallbacks"] == "default"
    assert "temperature" not in k and "thinking" not in k
    assert client.last_usage == {"input_tokens": 1200, "output_tokens": 300}


@pytest.mark.parametrize(("stop_reason", "text", "message"), [
    ("refusal", "", "declined"),
    ("max_tokens", '{"criteria": [', "cut off"),
    ("end_turn", "not json", "invalid JSON"),
    ("end_turn", json.dumps([1, 2]), "unexpected format"),
])
def test_unusable_replies_raise_llm_error(stop_reason, text, message):
    with pytest.raises(LLMError, match=message):
        AnthropicJsonClient("unused", sdk=StubSdk(stop_reason, text)).complete_json("s", "u", {})


def test_bootstrap_provider_registry():
    assert build_llm_client(Settings(llm_api_key="")) is None  # no key: LLM criteria not assessable
    assert isinstance(build_llm_client(Settings(llm_api_key="sk-test")), AnthropicJsonClient)
    with pytest.raises(ValueError, match="unknown LLM provider"):
        build_llm_client(Settings(llm_api_key="k", llm_provider="nope"))


def _api_error(cls, status: int, message: str):
    import httpx2

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(message, response=httpx2.Response(status, request=request), body=None)


class RaisingSdk:
    def __init__(self, error):
        def create(**kwargs):
            raise error

        self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))


@pytest.mark.parametrize(("error", "expected"), [
    (("BadRequestError", 400, "Your credit balance is too low to access the Anthropic API."),
     "run out of credit"),
    (("PaymentRequiredError", 402, "Payment required"), "run out of credit"),
    (("ContractSpendLimitReachedError", 429, "Spend limit reached"), "run out of credit"),
    (("RateLimitError", 429, "Too many requests"), "busy (rate limited)"),
    (("AuthenticationError", 401, "invalid x-api-key"), "API key is not valid"),
    (("InternalServerError", 500, "Overloaded"), "HTTP 500"),
])
def test_api_errors_become_plain_reasons(error, expected):
    import anthropic

    name, status, message = error
    err = _api_error(getattr(anthropic, name), status, message)
    with pytest.raises(LLMError, match=expected.replace("(", r"\(").replace(")", r"\)")) as raised:
        AnthropicJsonClient("unused", sdk=RaisingSdk(err)).complete_json("s", "u", {})
    assert "sk-" not in str(raised.value)

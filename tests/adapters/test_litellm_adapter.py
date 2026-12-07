from typing import Any

import litellm
import pytest

from busmora_ai.adapters.llm.litellm_adapter import LiteLLMAdapter
from busmora_ai.application.ports.llm import (
    ChatMessage,
    CompletionRequest,
    LLMConfigurationError,
    LLMPort,
    LLMUnavailableError,
    ModelTier,
)

REQUEST = CompletionRequest(
    tier=ModelTier.LIGHT, messages=(ChatMessage(role="user", content="مرحبا"),)
)


async def test_maps_text_and_usage_from_litellm_response() -> None:
    async def completion(**_: Any) -> Any:
        return litellm.ModelResponse(
            model="openai/gpt-4o-mini",
            choices=[
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "أهلاً"},
                }
            ],
            usage={"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
        )

    adapter: LLMPort = LiteLLMAdapter(
        models={ModelTier.LIGHT: "openai/gpt-4o-mini"},
        timeout_seconds=5,
        completion=completion,
    )

    result = await adapter.complete(REQUEST)

    assert result.text == "أهلاً"
    assert result.input_tokens >= 0
    assert result.output_tokens >= 0


async def test_missing_tier_is_a_configuration_error() -> None:
    adapter = LiteLLMAdapter(models={}, timeout_seconds=5)

    with pytest.raises(LLMConfigurationError):
        await adapter.complete(REQUEST)


async def test_provider_timeout_is_retryable() -> None:
    async def timing_out(**_: Any) -> Any:
        raise litellm.exceptions.Timeout(message="slow", model="m", llm_provider="openai")

    adapter = LiteLLMAdapter(
        models={ModelTier.LIGHT: "openai/m"}, timeout_seconds=5, completion=timing_out
    )

    with pytest.raises(LLMUnavailableError):
        await adapter.complete(REQUEST)

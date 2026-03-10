"""LLM client using OpenAI SDK (compatible with Ollama and vLLM)."""

import json
import time

import structlog
from openai import AsyncOpenAI

from app.config import settings
from app.utils.exceptions import LLMError, LLMTimeoutError, LLMValidationError

logger = structlog.get_logger(__name__)


class LLMClient:
    """Async LLM client that works with both Ollama and vLLM via OpenAI SDK."""

    def __init__(self) -> None:
        self._client = AsyncOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=settings.llm_timeout,
        )
        self._model = settings.llm_model

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        response_format: dict | None = None,
    ) -> str:
        """Generate text completion from the LLM.

        Args:
            prompt: The user prompt.
            system_prompt: Optional system message.
            max_tokens: Max tokens in response (defaults to settings).
            temperature: Sampling temperature (defaults to settings).
            response_format: Optional JSON mode config.

        Returns:
            The generated text.

        Raises:
            LLMError: If generation fails.
            LLMTimeoutError: If request times out.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs = {
            "model": self._model,
            "messages": messages,
            "max_tokens": max_tokens or settings.llm_max_tokens,
            "temperature": temperature if temperature is not None else settings.llm_temperature,
        }
        if response_format:
            kwargs["response_format"] = response_format

        # Ollama keep_alive: keeps model loaded in memory for prompt prefix
        # caching (system prompt KV-cache is reused across calls)
        kwargs["extra_body"] = {"keep_alive": settings.llm_keep_alive}

        start = time.monotonic()
        try:
            response = await self._client.chat.completions.create(**kwargs)
            duration = time.monotonic() - start

            content = response.choices[0].message.content or ""
            usage = response.usage

            logger.info(
                "llm_generation_complete",
                model=self._model,
                duration_s=round(duration, 2),
                prompt_tokens=usage.prompt_tokens if usage else None,
                completion_tokens=usage.completion_tokens if usage else None,
            )
            return content.strip()

        except TimeoutError as e:
            duration = time.monotonic() - start
            logger.error("llm_timeout", duration_s=round(duration, 2))
            raise LLMTimeoutError(
                f"LLM request timed out after {duration:.1f}s"
            ) from e
        except Exception as e:
            duration = time.monotonic() - start
            logger.error("llm_error", error=str(e), duration_s=round(duration, 2))
            raise LLMError(f"LLM generation failed: {e}") from e

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict:
        """Generate and parse a JSON response from the LLM.

        Raises:
            LLMValidationError: If response is not valid JSON.
        """
        # Request JSON mode if supported
        response_format = {"type": "json_object"}

        raw = await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            response_format=response_format,
        )

        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            logger.error("llm_json_parse_error", raw_response=raw[:500])
            raise LLMValidationError(
                f"LLM returned invalid JSON: {e}"
            ) from e

    async def generate_streaming(
        self,
        prompt: str,
        system_prompt: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ):
        """Generate text with streaming (yields chunks).

        Yields:
            str: Text chunks as they arrive.
        """
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            stream = await self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                max_tokens=max_tokens or settings.llm_max_tokens,
                temperature=temperature if temperature is not None else settings.llm_temperature,
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            logger.error("llm_streaming_error", error=str(e))
            raise LLMError(f"LLM streaming failed: {e}") from e

    async def health_check(self) -> bool:
        """Check if the LLM endpoint is reachable."""
        try:
            models = await self._client.models.list()
            return len(models.data) > 0
        except Exception as e:
            logger.error("llm_health_check_failed", error=str(e))
            return False


# Singleton instance
llm_client = LLMClient()

"""A small, vendor-neutral "give me this Pydantic model" call with ordered fallback.

Gemini is called directly from many places in the app; this seam exists so new features (first:
the offerings importer) can try Groq first and fall back to Gemini — or the other way round —
without each feature knowing which vendor answered. Groq is spoken to over its OpenAI-compatible
HTTP API with `httpx`, so it adds no dependency."""

import asyncio
import json
import logging
import re
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings
from app.modules.ai_recommendation.gemini_client import (
    MAX_OUTPUT_TOKENS,
    GeminiClientError,
    generate_structured,
)
from app.modules.usage.recorder import elapsed_ms, record_usage, started

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
# Groq's free tier limits tokens per minute, so back-to-back calls get 429 with a Retry-After.
# A short wait usually clears it; anything longer falls through to the next vendor instead.
_GROQ_MAX_WAIT_SECONDS = 20.0
_GROQ_ATTEMPTS = 2
# After a 429 that gives no Retry-After, how long to leave Groq alone.
_GROQ_DEFAULT_COOLDOWN_SECONDS = 60.0
# Rough size of an answer, used with the prompt length to guess what a call will take from the
# per-minute token budget (our calls send about 1,300 tokens and get about 700 back).
_GROQ_EXPECTED_OUTPUT_TOKENS = 1024


@dataclass
class _GroqLimit:
    """What Groq last told us about one model's per-minute token budget, shared by every call in
    this process. Groq's limits are per model and per organisation, so the API and the worker (two
    processes, one key) each learn the remaining budget from the headers of their own replies."""

    cooldown_until: float = 0.0  # monotonic time; no call before this after a 429
    remaining_tokens: int | None = None  # from x-ratelimit-remaining-tokens
    reset_at: float = 0.0  # monotonic time when that budget refills


_groq_limits: dict[str, _GroqLimit] = {}


def reset_groq_limits() -> None:
    """Forget what Groq said about its limits (tests start each case from a clean slate)."""
    _groq_limits.clear()


def _groq_wait_needed(model: str, estimated_tokens: int) -> float:
    """Seconds to wait before this call may go to Groq: 0 when it can go now. Never guesses a
    budget of its own; it only acts on what Groq said (a 429, or the tokens it says are left)."""
    limit = _groq_limits.get(model)
    if limit is None:
        return 0.0
    now = time.monotonic()
    wait = max(0.0, limit.cooldown_until - now)
    if (
        limit.remaining_tokens is not None
        and limit.remaining_tokens < estimated_tokens
        and limit.reset_at > now
    ):
        wait = max(wait, limit.reset_at - now)
    return wait


_DURATION_PART = re.compile(r"(\d+(?:\.\d+)?)(ms|h|m|s)")


def _groq_duration(value: str | None) -> float | None:
    """Groq's reset headers look like "7.66s", "2m59.56s" or "120ms"."""
    if not value:
        return None
    parts = _DURATION_PART.findall(value)
    if not parts:
        return None
    scale = {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}
    return sum(float(number) * scale[unit] for number, unit in parts)


def _learn_groq_limits(model: str, resp: httpx.Response) -> None:
    """Remember what this reply says about the budget, so the next call does not go in blind."""
    limit = _groq_limits.setdefault(model, _GroqLimit())
    now = time.monotonic()
    remaining = resp.headers.get("x-ratelimit-remaining-tokens")
    reset = _groq_duration(resp.headers.get("x-ratelimit-reset-tokens"))
    if remaining is not None:
        try:
            limit.remaining_tokens = int(float(remaining))
        except ValueError:
            limit.remaining_tokens = None
        limit.reset_at = now + (reset if reset is not None else 60.0)
    if resp.status_code == 429:
        wait = _retry_after_seconds(resp, cap=None)
        if wait is None:
            wait = reset if reset is not None else _GROQ_DEFAULT_COOLDOWN_SECONDS
        limit.cooldown_until = max(limit.cooldown_until, now + wait)


class LLMError(RuntimeError):
    """This vendor could not give a valid answer (not configured, rate limited, bad output). The
    fallback chain treats it as "try the next one", never as a crash."""


class StructuredLLM(ABC):
    # Whether this vendor may be sent prompts that contain personal data. Off by default so a new
    # vendor is excluded from such chains until someone decides otherwise.
    allows_personal_data = False

    name: str
    # The model this vendor calls, so the chain can say which one answered.
    model: str = ""

    @abstractmethod
    async def generate(self, prompt: str, schema: type[T]) -> T: ...


class GroqStructuredLLM(StructuredLLM):
    name = "groq"

    def __init__(self, settings: Settings, model: str | None = None) -> None:
        self.allows_personal_data = settings.groq_may_receive_personal_data
        self._api_key = settings.groq_api_key
        self._model = model or settings.groq_model
        self.model = self._model
        self._timeout = settings.groq_timeout_seconds

    async def generate(self, prompt: str, schema: type[T]) -> T:
        if not self._api_key:
            raise LLMError("GROQ_API_KEY is not configured")
        # JSON mode needs the word "JSON" in the prompt and does not enforce a schema, so the
        # schema is spelled out in the prompt and the reply is validated against it afterwards.
        full_prompt = (
            f"{prompt}\n\nReply with a single JSON object that matches this JSON schema, and "
            f"nothing else:\n{json.dumps(schema.model_json_schema())}"
        )
        body = {
            "model": self._model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "user", "content": full_prompt}],
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        # G8: never send a call Groq has already said it will refuse. A short wait is waited out;
        # a longer one skips Groq without a request, and the chain moves on to the next vendor.
        estimated = len(full_prompt) // 4 + _GROQ_EXPECTED_OUTPUT_TOKENS
        wait = _groq_wait_needed(self._model, estimated)
        if wait > _GROQ_MAX_WAIT_SECONDS:
            raise LLMError(
                f"Groq skipped: its per-minute limit for {self._model} refills in {wait:.0f}s "
                "(no request sent)"
            )
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            for attempt in range(_GROQ_ATTEMPTS):
                begin = started()
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    resp = await client.post(_GROQ_URL, headers=headers, json=body)
                await _meter_groq(self._model, resp, begin)
                _learn_groq_limits(self._model, resp)
                retry_after = _retry_after_seconds(resp)
                if (
                    resp.status_code == 429
                    and attempt + 1 < _GROQ_ATTEMPTS
                    and retry_after is not None
                ):
                    await asyncio.sleep(retry_after)
                    continue
                break
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return schema.model_validate_json(content)
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"Groq request failed ({exc.response.status_code})") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"Could not reach Groq: {exc}") from exc
        except (KeyError, IndexError, TypeError, ValueError, ValidationError) as exc:
            raise LLMError(f"Groq did not return a valid answer: {exc}") from exc


def _groq_error(resp: httpx.Response) -> str:
    """Why Groq refused: its own message (for example which rate limit was hit) with the status."""
    try:
        message = resp.json().get("error", {}).get("message")
    except Exception:  # noqa: BLE001 - a body that is not JSON just has no message
        message = None
    return f"HTTP {resp.status_code}: {message}" if message else f"HTTP {resp.status_code}"


async def _meter_groq(model: str, resp: httpx.Response, begin: float) -> None:
    ok = resp.status_code < 400
    tokens_in = tokens_out = None
    if ok:
        try:
            usage = resp.json().get("usage") or {}
            tokens_in, tokens_out = usage.get("prompt_tokens"), usage.get("completion_tokens")
        except Exception:  # noqa: BLE001 - a body without usage just means no token counts
            pass
    await record_usage(
        provider="groq",
        kind="llm",
        status="ok" if ok else "error",
        model=model,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        latency_ms=elapsed_ms(begin),
        error=None if ok else _groq_error(resp),
    )


def _retry_after_seconds(
    resp: httpx.Response, cap: float | None = _GROQ_MAX_WAIT_SECONDS
) -> float | None:
    """How long Groq asks us to wait; with a cap, only when that is short enough to wait for."""
    try:
        seconds = float(resp.headers.get("retry-after", ""))
    except ValueError:
        return None
    if seconds < 0 or (cap is not None and seconds > cap):
        return None
    return seconds


class GeminiStructuredLLM(StructuredLLM):
    name = "gemini"
    allows_personal_data = True

    def __init__(self, settings: Settings) -> None:
        self._api_key = settings.gemini_api_key
        self._model = settings.gemini_model
        self.model = self._model

    async def generate(self, prompt: str, schema: type[T]) -> T:
        if not self._api_key:
            raise LLMError("GEMINI_API_KEY is not configured")
        try:
            return await generate_structured(
                api_key=self._api_key,
                model=self._model,
                prompt=prompt,
                schema=schema,
                temperature=0,
                max_output_tokens=MAX_OUTPUT_TOKENS,
            )
        except GeminiClientError as exc:  # "this vendor failed": the chain moves on
            raise LLMError(str(exc)) from exc


class FallbackStructuredLLM(StructuredLLM):
    """Tries each vendor in order and returns the first valid answer, remembering which ones
    answered (`used`) so a run can report it."""

    name = "fallback"

    def __init__(self, vendors: list[StructuredLLM]) -> None:
        self._vendors = vendors
        self.used: set[str] = set()
        # The model behind the most recent answer; read it right after the call it belongs to.
        self.last_model: str | None = None
        # Set on a chain made by `restricted_to`, so the full chain also learns who answered.
        self._parent: FallbackStructuredLLM | None = None

    @property
    def vendors(self) -> list[tuple[str, str]]:
        """(vendor, model) for each vendor in the chain, in the order they are tried."""
        return [(vendor.name, vendor.model) for vendor in self._vendors]

    def restricted_to(self, names: set[str]) -> "FallbackStructuredLLM":
        """The same chain with only these vendors, sharing the record of who answered. Used for
        prompts that may only go to some vendors (passages from our documents: Gemini only, G1)."""
        chain = FallbackStructuredLLM([v for v in self._vendors if v.name in names])
        chain.used = self.used
        chain._parent = self
        return chain

    @property
    def is_empty(self) -> bool:
        return not self._vendors

    async def generate(self, prompt: str, schema: type[T]) -> T:
        errors: list[str] = []
        for vendor in self._vendors:
            try:
                result = await vendor.generate(prompt, schema)
            except LLMError as exc:
                logger.info("%s could not answer, trying the next: %s", vendor.name, exc)
                errors.append(f"{vendor.name}: {exc}")
                continue
            self.used.add(vendor.name)
            self.last_model = vendor.model or None
            if self._parent is not None:
                self._parent.last_model = self.last_model
            return result
        raise LLMError("; ".join(errors) or "no language model is configured")


def build_structured_llm(
    settings: Settings,
    order: str | None = None,
    groq_model: str | None = None,
    personal_data: bool = False,
) -> FallbackStructuredLLM:
    """`order` is a comma list such as "groq,gemini"; unknown names are ignored. `groq_model`
    swaps in a different Groq model (the light screening one) for this chain. With
    `personal_data=True` the chain only contains vendors cleared to receive personal data, so a
    prompt with names or emails can never fall through to one that is not."""
    names = [n.strip().lower() for n in (order or settings.offerings_llm_order).split(",")]
    vendors: list[StructuredLLM] = []
    for name in names:
        if name == "groq":
            vendors.append(GroqStructuredLLM(settings, groq_model))
        elif name == "gemini":
            vendors.append(GeminiStructuredLLM(settings))
    if personal_data:
        vendors = [v for v in vendors if v.allows_personal_data]
    return FallbackStructuredLLM(vendors)

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, List

import anthropic
import groq
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.core.config import settings

logger = logging.getLogger(__name__)


PROVIDER_ALIASES = {
    "groq": "groq",
    "claude": "anthropic",
    "anthropic": "anthropic",
}


def normalize_provider(raw: str) -> str:
    key = (raw or "").strip().lower()
    return PROVIDER_ALIASES.get(key, key)


# The free Groq plan allows a small number of tokens per minute, so waiting up to
# about a minute is normal. A longer wait means the daily limit was reached.
MAX_WAIT_SECONDS = 75

RATE_LIMIT_ERRORS = (groq.RateLimitError, anthropic.RateLimitError)
CONNECTION_ERRORS = (groq.APIConnectionError, anthropic.APIConnectionError)
SERVER_ERRORS = (groq.InternalServerError, anthropic.InternalServerError)


def _retry_after(exc: BaseException) -> float:
    try:
        return float(exc.response.headers.get("retry-after", 0))
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _is_temporary(exc: BaseException) -> bool:
    if isinstance(exc, RATE_LIMIT_ERRORS):
        return _retry_after(exc) <= MAX_WAIT_SECONDS
    return isinstance(exc, CONNECTION_ERRORS + SERVER_ERRORS)


def _describe(exc: BaseException) -> str:
    """Error text for the grading status page."""
    if isinstance(exc, RATE_LIMIT_ERRORS):
        seconds = _retry_after(exc)
        when = f"in about {round(seconds / 60)} minutes" if seconds > MAX_WAIT_SECONDS else "in a few minutes"
        return f"usage limit reached, start the grading again {when}"
    if isinstance(exc, (groq.AuthenticationError, anthropic.AuthenticationError)):
        return "the API key was not accepted"
    return str(exc)


_backoff = wait_exponential(multiplier=2, min=2, max=30)


def _wait(retry_state) -> float:
    asked = _retry_after(retry_state.outcome.exception())
    return asked + 1 if asked else _backoff(retry_state)


@dataclass
class ProviderConfig:
    provider: str
    model: str
    api_key: str
    base_url: str | None = None


class LLMService:
    def __init__(self) -> None:
        primary = normalize_provider(settings.LLM_PROVIDER)
        order = [primary] + [normalize_provider(v) for v in settings.LLM_FALLBACK_ORDER.split(",")]
        self._providers = []
        for provider in dict.fromkeys(order):
            cfg = self._build_provider_config(provider)
            if cfg:
                if provider == primary and settings.LLM_MODEL:
                    cfg.model = settings.LLM_MODEL
                self._providers.append(cfg)

    @staticmethod
    def _build_provider_config(provider: str) -> ProviderConfig | None:
        if provider == "groq":
            if not settings.GROQ_API_KEY:
                return None
            return ProviderConfig(
                provider="groq",
                model=settings.GROQ_MODEL,
                api_key=settings.GROQ_API_KEY,
            )
        if provider == "anthropic":
            if not settings.ANTHROPIC_API_KEY:
                return None
            return ProviderConfig(
                provider="anthropic",
                model=settings.ANTHROPIC_MODEL,
                api_key=settings.ANTHROPIC_API_KEY,
            )
        return None

    def invoke_json(self, prompt: str, trace: Dict[str, Any]) -> Dict[str, Any]:
        if not self._providers:
            raise RuntimeError("No LLM is configured. Set GROQ_API_KEY in server/.env (free at console.groq.com).")

        errors: List[str] = []
        for cfg in self._providers:
            try:
                logger.info("llm.request provider=%s trace=%s", cfg.provider, trace)
                raw = self._invoke_provider(cfg, prompt)
                result = self._parse_json(raw)
                if not isinstance(result, dict):
                    raise ValueError("the answer was not a JSON object")
                return result
            except Exception as exc:
                errors.append(f"{cfg.provider}: {_describe(exc)}")
                logger.warning("llm.provider_failed provider=%s error=%s", cfg.provider, exc)
        raise RuntimeError(f"The LLM could not grade this answer. {' | '.join(errors)}")

    @retry(
        retry=retry_if_exception(_is_temporary),
        stop=stop_after_attempt(settings.LLM_MAX_RETRIES),
        wait=_wait,
        reraise=True,
    )
    def _invoke_provider(self, cfg: ProviderConfig, prompt: str) -> str:
        timeout = settings.LLM_REQUEST_TIMEOUT_SECONDS

        if cfg.provider == "groq":
            client = groq.Groq(api_key=cfg.api_key, timeout=timeout, max_retries=0)
            res = client.chat.completions.create(
                model=cfg.model,
                temperature=settings.LLM_TEMPERATURE,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            return (res.choices[0].message.content or "").strip()

        if cfg.provider == "anthropic":
            client = anthropic.Anthropic(api_key=cfg.api_key, timeout=timeout, max_retries=0)
            # Current Claude models do not accept a temperature.
            res = client.beta.messages.create(
                model=cfg.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "medium"},
                messages=[{"role": "user", "content": prompt}],
            )
            if res.stop_reason != "end_turn":
                raise RuntimeError(f"no usable answer ({res.stop_reason})")
            return "".join(block.text for block in res.content if block.type == "text")

        raise ValueError(f"Unknown provider: {cfg.provider}")

    @staticmethod
    def _parse_json(raw: str) -> Dict[str, Any]:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            start = raw.find("{")
            end = raw.rfind("}")
            if start >= 0 and end > start:
                return json.loads(raw[start : end + 1])
            raise


llm_service = LLMService()

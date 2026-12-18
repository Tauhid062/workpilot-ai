"""Claude through the official Anthropic SDK.

* Structured results use output_config.format with a JSON schema and are
  validated again on our side.
* Server-side refusal fallbacks are on by default (AI_REFUSAL_FALLBACKS);
  set it to an empty value to turn them off.
* The SDK retries rate limits and overloads itself (max_retries); what still
  fails is turned into a clear ServiceError, never into fake output.
"""
import json
import logging

import anthropic
from django.conf import settings

from apps.core.exceptions import ServiceError

from .base import AIProvider, AIResult, AIUsage, ChatResponse

log = logging.getLogger(__name__)
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _usage(resp) -> AIUsage:
    u = getattr(resp, "usage", None)
    if u is None:
        return AIUsage()
    return AIUsage(
        input_tokens=u.input_tokens or 0,
        output_tokens=u.output_tokens or 0,
        cache_read_tokens=getattr(u, "cache_read_input_tokens", 0) or 0,
        cache_write_tokens=getattr(u, "cache_creation_input_tokens", 0) or 0,
    )


def _check_stop(resp):
    if resp.stop_reason == "refusal":
        details = getattr(resp, "stop_details", None)
        category = getattr(details, "category", None) if details else None
        log.info("Claude declined a request (category=%s, request=%s)", category, resp._request_id)
        raise ServiceError(
            "Claude declined this request. Rephrase it and try again.", code="ai_refused", status_code=422
        )
    if resp.stop_reason == "max_tokens":
        raise ServiceError(
            "The AI answer was cut off before it finished. Try a shorter input.",
            code="ai_truncated",
            status_code=502,
        )


class AnthropicProvider(AIProvider):
    name = "anthropic"
    is_demo = False

    def __init__(self):
        self.model = settings.AI_MODEL
        self.client = anthropic.Anthropic(
            api_key=settings.ANTHROPIC_API_KEY,
            timeout=settings.AI_TIMEOUT_SECONDS,
            max_retries=2,
        )

    # --- one request ----------------------------------------------------------
    def _create(self, **kwargs):
        kwargs.setdefault("model", self.model)
        kwargs.setdefault("max_tokens", settings.AI_MAX_TOKENS)
        fallbacks = settings.AI_REFUSAL_FALLBACKS
        try:
            if fallbacks:
                return self.client.beta.messages.create(betas=[FALLBACK_BETA], fallbacks=fallbacks, **kwargs)
            return self.client.messages.create(**kwargs)
        except anthropic.RateLimitError as exc:
            raise ServiceError(
                "The AI service is busy right now. Wait a minute and try again.",
                code="ai_rate_limited",
                status_code=429,
            ) from exc
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            log.error("Anthropic rejected the API key: %s", exc.__class__.__name__)
            raise ServiceError(
                "The AI key was rejected. An administrator needs to check ANTHROPIC_API_KEY.",
                code="ai_not_configured",
                status_code=503,
            ) from exc
        except anthropic.BadRequestError as exc:
            log.warning("Anthropic bad request: %s", exc.message)
            raise ServiceError(
                "The AI service couldn't process this request.", code="ai_request_rejected", status_code=502
            ) from exc
        except anthropic.APITimeoutError as exc:
            raise ServiceError("The AI service took too long to answer. Try again.", code="ai_timeout", status_code=504) from exc
        except anthropic.APIConnectionError as exc:
            raise ServiceError("Couldn't reach the AI service. Try again shortly.", code="ai_unavailable", status_code=503) from exc
        except anthropic.APIStatusError as exc:
            log.warning("Anthropic error %s", exc.status_code)
            raise ServiceError(
                "The AI service had a problem. Try again shortly.", code="ai_unavailable", status_code=503
            ) from exc

    # --- interface ------------------------------------------------------------
    def generate(self, *, task, system, prompt, schema, context) -> AIResult:
        resp = self._create(
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": settings.AI_EFFORT,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        _check_stop(resp)
        text = next((b.text for b in resp.content if b.type == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise ServiceError("The AI answer wasn't valid JSON. Try again.", code="ai_bad_output", status_code=502) from exc
        return AIResult(
            data=data,
            provider=self.name,
            model=resp.model,
            is_demo=False,
            usage=_usage(resp),
            request_id=resp._request_id or "",
        )

    def converse(self, *, system, messages, tools) -> ChatResponse:
        resp = self._create(
            system=system,
            messages=messages,
            tools=tools,
            output_config={"effort": settings.AI_EFFORT},
            cache_control={"type": "ephemeral"},
        )
        if resp.stop_reason == "refusal":
            _check_stop(resp)
        return ChatResponse(
            content=[b.model_dump(mode="json", exclude_none=True) for b in resp.content],
            stop_reason=resp.stop_reason,
            provider=self.name,
            model=resp.model,
            usage=_usage(resp),
            request_id=resp._request_id or "",
        )

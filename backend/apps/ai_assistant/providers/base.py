"""The provider interface every AI feature talks to.

`get_provider()` returns the Claude provider when an API key is configured
and the deterministic demo provider otherwise (or when AI_PROVIDER=demo).
A configured provider that fails raises a ServiceError; callers never fall
back to demo output on their own, so a failure is never shown as a result.
"""
from dataclasses import dataclass, field

from django.conf import settings

from apps.core.exceptions import ServiceError


@dataclass
class AIUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0


@dataclass
class AIResult:
    data: dict
    provider: str
    model: str
    is_demo: bool
    usage: AIUsage = field(default_factory=AIUsage)
    request_id: str = ""


@dataclass
class ChatResponse:
    # Content blocks as plain dicts, exactly as the model returned them, so the
    # tool loop can send them back unchanged.
    content: list
    stop_reason: str
    provider: str
    model: str
    usage: AIUsage = field(default_factory=AIUsage)
    request_id: str = ""

    @property
    def text(self):
        return "\n\n".join(b["text"] for b in self.content if b.get("type") == "text" and b.get("text")).strip()

    @property
    def tool_uses(self):
        return [b for b in self.content if b.get("type") == "tool_use"]


class AIProvider:
    name = "base"
    is_demo = False
    model = ""

    def generate(self, *, task: str, system: str, prompt: str, schema: dict, context: dict) -> AIResult:
        """Return JSON that matches `schema`. `task` and `context` let the demo
        provider build its answer without a model."""
        raise NotImplementedError

    def converse(self, *, system: str, messages: list, tools: list) -> ChatResponse:
        raise NotImplementedError


def get_provider() -> AIProvider:
    choice = (settings.AI_PROVIDER or "").lower()
    if choice == "demo":
        from .demo import DemoProvider

        return DemoProvider()
    if choice == "anthropic":
        if not settings.ANTHROPIC_API_KEY:
            raise ServiceError(
                "AI_PROVIDER is set to anthropic but ANTHROPIC_API_KEY is empty.",
                code="ai_not_configured",
                status_code=503,
            )
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider()
    raise ServiceError(f"Unknown AI_PROVIDER '{choice}'. Use anthropic or demo.", code="ai_not_configured", status_code=503)


def provider_status() -> dict:
    """What the UI may know about the AI setup. Never includes the key."""
    choice = (settings.AI_PROVIDER or "").lower()
    configured = choice == "demo" or bool(settings.ANTHROPIC_API_KEY)
    return {
        "provider": choice,
        "model": settings.AI_MODEL if choice == "anthropic" else "demo",
        "demo": choice == "demo",
        "configured": configured,
        "monthly_token_limit": settings.AI_MONTHLY_TOKEN_LIMIT,
    }

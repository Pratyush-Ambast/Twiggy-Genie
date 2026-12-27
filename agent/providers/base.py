"""AI Provider abstraction interface for Genie."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..tools.mcp_adapter import MCPToolExecutor


@dataclass
class AgentTurnResult:
    response_text: str
    provider: str
    model_name: str
    traces: list[dict[str, Any]] = field(default_factory=list)
    cart: dict[str, Any] | None = None
    preview: dict[str, Any] | None = None
    order: dict[str, Any] | None = None
    confirmation_required: bool = False
    requires_high_value_confirm: bool = False
    asks_clarifying_question: bool = False
    refused_or_alternative: bool = False
    context_updates: dict[str, Any] = field(default_factory=dict)
    tokens_used: int | None = None
    estimated_cost_usd: float | None = None
    retry_count: int = 0
    duplicate_calls_skipped: int = 0
    loop_limit_hit: bool = False
    error_category: str | None = None


class AIProvider(ABC):
    name: str
    model_name: str

    @abstractmethod
    async def run_turn(
        self,
        *,
        user_message: str,
        profile: dict[str, Any],
        history: list[dict[str, str]],
        context: dict[str, Any],
        executor: MCPToolExecutor,
        preferences: dict[str, Any] | None = None,
        weather: dict[str, Any] | None = None,
        explicit_confirm: bool = False,
        explicit_confirm_high_value: bool = False,
        confirmation_id: str | None = None,
        second_confirmation_id: str | None = None,
    ) -> AgentTurnResult:
        raise NotImplementedError

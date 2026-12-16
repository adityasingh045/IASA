"""Future adapter boundary, not an implemented connection or execution engine.
Registering metadata in the UI does not load an adapter.
"""
from typing import Any, Literal, Protocol
from pydantic import BaseModel, Field

class ConnectorStatus(BaseModel):
    state: Literal['healthy','degraded','unavailable','unknown','not_configured']
    checked_at: str | None = None
    reason: str

class ToolDefinition(BaseModel):
    name: str
    description: str
    arguments_schema: dict[str, Any]
    risk: Literal['read_only','controlled','restricted']
    required_permission: str

class ToolResult(BaseModel):
    outcome: Literal['success','error']
    data: dict[str, Any] = Field(default_factory=dict)
    observed_at: str
    error_code: str | None = None

class ProjectAdapter(Protocol):
    async def health(self) -> ConnectorStatus: ...
    def tools(self) -> list[ToolDefinition]: ...
    async def invoke(self, tool_name: str, validated_arguments: dict[str, Any]) -> ToolResult: ...

# No implementations, network clients, credentials or dynamic plugin loading exist.
# Future orchestration must authorize every call BEFORE invoke, validate arguments,
# resolve approvals, apply bounded timeouts, sanitize outputs, and audit outcomes.

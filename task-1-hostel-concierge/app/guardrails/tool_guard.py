"""Allowlist enforcement for tools exposed to the language model."""

class ToolGuard:
    ALLOWED_AGENT_TOOLS = frozenset({"get_my_booking", "request_booking_action"})

    @classmethod
    def validate_tool_names(cls, tool_names: set[str]) -> None:
        actual = set(tool_names)
        missing = cls.ALLOWED_AGENT_TOOLS - actual
        unexpected = actual - cls.ALLOWED_AGENT_TOOLS
        if missing or unexpected:
            details = []
            if missing:
                details.append(f"missing tools: {sorted(missing)}")
            if unexpected:
                details.append(f"unexpected tools: {sorted(unexpected)}")
            raise RuntimeError("MCP tool allowlist validation failed (" + "; ".join(details) + ").")

    @classmethod
    def assert_allowed(cls, tool_name: str) -> None:
        if tool_name not in cls.ALLOWED_AGENT_TOOLS:
            raise PermissionError(f"Tool '{tool_name}' is not allowed for this agent.")

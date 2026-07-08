"""
Executor - takes a validated ToolCallPlan, runs it through the ToolRouter,
and returns a typed OperationResult. This is the ONLY place execution
actually happens, per your spec: "The LLM should only decide which tool to
call. The actual execution must always happen in Python."

Design rationale
-----------------
The Executor deliberately does not catch-and-swallow exceptions - it lets
AgentError subclasses propagate to main.py (or eventually an API layer),
which is responsible for turning them into a user-facing message. This
keeps error *handling policy* (retry? alert? just report?) out of the
Executor, matching the separation of concerns principle used throughout.
"""

from __future__ import annotations

from agent.planner import ToolCallPlan
from agent.tool_router import ToolRouter
from models.results import OperationResult
from utils.logger import get_operation_logger


class Executor:
    def __init__(self, tool_router: ToolRouter) -> None:
        self._router = tool_router
        self._log = get_operation_logger(__name__, operation="executor")

    def execute(self, plan: ToolCallPlan) -> OperationResult:
        self._log = get_operation_logger(__name__, server_name=plan.server.server_name, operation=plan.tool_name)
        self._log.info("Executing plan: tool=%s parameters=%s", plan.tool_name, plan.parameters)

        tool = self._router.get_tool(plan.tool_name)
        result = tool.run(plan.server, **plan.parameters)

        self._log.info("Execution finished: status=%s duration=%.2fs", result.status, result.duration_seconds)
        return result

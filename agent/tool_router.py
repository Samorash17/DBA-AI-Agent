"""
ToolRouter - maps a tool name string to a constructed tool instance.

Design rationale
-----------------
This is the ONLY place that knows the full list of available tools. Adding
a Future Scope tool (create_user, vacuum, health_check, ...) later means:
  1. Write tools/whatever_tool.py (extends BaseTool)
  2. Register it here with one line

Nothing in agent/planner.py or agent/executor.py needs to change. This is
the Open/Closed Principle in practice: ToolRouter is open for extension
(register more tools) but the rest of the agent layer is closed for
modification.
"""

from __future__ import annotations

from database.connection_manager import ConnectionManager
from database.postgres_client import PostgresClient
from tools.backup_tool import BackupTool
from tools.base_tool import BaseTool
from tools.restore_tool import RestoreTool
from tools.validation_tool import ValidationTool
from utils.exceptions import PlanningError


class ToolRouter:
    def __init__(self, connection_manager: ConnectionManager, postgres_client: PostgresClient) -> None:
        validation_tool = ValidationTool(connection_manager, postgres_client)
        self._tools: dict[str, BaseTool] = {
            "backup": BackupTool(connection_manager, postgres_client),
            "restore": RestoreTool(connection_manager, postgres_client, validation_tool),
            "validate": validation_tool,
        }

    def get_tool(self, tool_name: str) -> BaseTool:
        try:
            return self._tools[tool_name]
        except KeyError:
            raise PlanningError(
                f"Unknown tool '{tool_name}'. Available tools: {', '.join(self._tools)}"
            )

    def available_tools(self) -> list[str]:
        return list(self._tools.keys())

"""
Planner - turns a natural language command into a validated ToolCallPlan.

Design rationale
-----------------
Per your spec, the local LLM (Qwen3/Devstral) comes later; for now the
Planner uses a simple rule-based interpreter. Critically, both the
rule-based version AND the future LLM version implement the exact same
interface: `plan(command: str, server: ServerIdentifier) -> ToolCallPlan`.
This means:

  - Swapping in a real LLM later is a change to ONE file
    (agent/llm_planner.py, added later), not a rewrite of Executor/main.py
  - The LLM (whichever one) is ONLY ever given `command` text and the
    list of available tool names/parameters - never ServerCredentials,
    never even the ServerIdentifier's raw value beyond what's needed to
    echo back into the plan. It decides WHICH tool and WHAT parameters;
    it never touches execution.
  - ToolCallPlan is deliberately a small, strictly-typed Pydantic model -
    exactly what you'd ask an LLM to return as structured JSON output
    later, validated the same way either way.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from models.server import ServerIdentifier
from utils.exceptions import PlanningError

_KEYWORDS = {
    "backup": ["backup", "dump", "back up"],
    "restore": ["restore", "recover"],
    "validate": ["validate", "check", "compare", "verify"],
}


class ToolCallPlan(BaseModel):
    tool_name: str
    server: ServerIdentifier
    parameters: dict = Field(default_factory=dict)
    rationale: str = ""


class RuleBasedPlanner:
    """
    Placeholder Planner used until the local LLM is wired in. Intentionally
    simple - its job right now is to prove the Planner -> Executor contract
    end-to-end, not to be clever about natural language.
    """

    def plan(self, command: str, server: ServerIdentifier, **extra_parameters) -> ToolCallPlan:
        normalized = command.lower()
        for tool_name, keywords in _KEYWORDS.items():
            if any(kw in normalized for kw in keywords):
                return ToolCallPlan(
                    tool_name=tool_name,
                    server=server,
                    parameters=extra_parameters,
                    rationale=f"Matched keyword for '{tool_name}' in command.",
                )
        raise PlanningError(
            f"Could not map command '{command}' to a known tool. "
            f"Try mentioning one of: backup, restore, validate."
        )

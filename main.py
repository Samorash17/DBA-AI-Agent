"""
main.py - composition root and simple CLI entry point.

Design rationale
-----------------
This is the ONLY file that wires concrete implementations together
(KeyVaultClient -> ConnectionManager -> PostgresClient -> ToolRouter ->
Executor). Every other module depends on abstractions/constructor
injection, not on this file - so unit tests can construct e.g. a
BackupTool with a fake ConnectionManager without importing main.py at all.

Flow implemented here matches the spec exactly:
  User -> server name -> natural language command -> Planner -> Tool
  Router -> Connection Manager -> Key Vault -> credentials -> Postgres
  Client -> Tool execution -> Validation -> result back to user.
"""

from __future__ import annotations

import sys

from agent.executor import Executor
from agent.planner import RuleBasedPlanner
from agent.tool_router import ToolRouter
from azure_integration.keyvault_client import KeyVaultClient
from config import settings
from database.connection_manager import ConnectionManager
from database.postgres_client import PostgresClient
from models.server import ServerIdentifier
from utils.exceptions import AgentError
from utils.logger import get_operation_logger, setup_logging


def build_executor() -> Executor:
    keyvault_client = KeyVaultClient(settings.key_vault_uri)
    connection_manager = ConnectionManager(keyvault_client)
    postgres_client = PostgresClient(connection_manager)
    tool_router = ToolRouter(connection_manager, postgres_client)
    return Executor(tool_router)


def main() -> None:
    setup_logging(settings.log_dir, level=settings.log_level)
    log = get_operation_logger(__name__, operation="main")

    server_name = input("PostgreSQL server name (e.g. pg-prod-eastus-01): ").strip()
    command = input("What would you like to do? (natural language): ").strip()

    server = ServerIdentifier(server_name=server_name)
    planner = RuleBasedPlanner()

    try:
        plan = planner.plan(command, server)
        print(f"\nPlanned action: tool='{plan.tool_name}' on server='{server.server_name}'")
        print(f"Reasoning: {plan.rationale}\n")

        executor = build_executor()
        result = executor.execute(plan)

        print("--- Result ---")
        print(result.model_dump_json(indent=2))

    except AgentError as exc:
        log.error("Operation failed: %s", exc)
        print(f"\n❌ {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()

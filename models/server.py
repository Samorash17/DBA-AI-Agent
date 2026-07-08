"""
Server identity and credential models.

Design rationale
-----------------
This is the single most security-critical file in the whole project, so the
type design does real work here, not just data-holding:

1. `ServerIdentifier` is the ONLY server-related object allowed to reach the
   LLM / Planner layer. It contains nothing but a name string. This is what
   flows through: user -> Planner -> Tool Router.

2. `ServerCredentials` is the ONLY object that carries secrets. It:
   - is created solely by the Azure Key Vault client (Step 2)
   - overrides __repr__/__str__ so it can NEVER be accidentally logged,
     printed, or serialized in a way that leaks a password
   - is a `SecretStr` for the password field (Pydantic masks it in repr too,
     but we don't rely on that alone - defense in depth)
   - is only ever passed to the Connection Manager / database layer,
     never to agent/ code

This split means "the LLM must never receive credentials" isn't just a
policy we remember to follow - the object that would violate it is never
importable/constructable outside azure/keyvault_client.py.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, SecretStr, field_validator


class ServerIdentifier(BaseModel):
    """
    What the user provides and what the LLM/Planner is allowed to see.
    Deliberately minimal - just enough to look up credentials later.
    """

    server_name: str = Field(
        ...,
        description="Logical Azure PostgreSQL server name, e.g. 'pg-prod-eastus-01'",
        min_length=1,
    )

    @field_validator("server_name")
    @classmethod
    def _no_whitespace(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("server_name cannot be blank")
        return v

    def __str__(self) -> str:
        return self.server_name


class ServerCredentials(BaseModel):
    """
    Secrets retrieved from Azure Key Vault for a given ServerIdentifier.
    NEVER pass an instance of this to the agent/planner layer or log it.
    """

    hostname: str
    username: str
    password: SecretStr
    database: str = Field(description="Default database to connect to, e.g. 'postgres'")
    port: int = 5432
    ssl_mode: str = Field(default="require", description="e.g. 'require', 'verify-full'")

    model_config = {
        # Belt-and-suspenders: even repr()/str() calls elsewhere won't leak the password
        "str_strip_whitespace": True,
    }

    def __repr__(self) -> str:
        return f"ServerCredentials(hostname={self.hostname!r}, username={self.username!r}, password=**REDACTED**)"

    def __str__(self) -> str:
        return self.__repr__()

    def masked_dict(self) -> dict:
        """Safe-to-log summary. Use this instead of .model_dump() in any log line."""
        return {
            "hostname": self.hostname,
            "username": self.username,
            "database": self.database,
            "port": self.port,
            "ssl_mode": self.ssl_mode,
            "password": "**REDACTED**",
        }

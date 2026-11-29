"""Output models: each becomes a tool's published output schema (IF-SW-2).

The SDK checks every successful result's structured content against its tool's model,
so a result can't drift from what the schema promises. Output models for the other tools
arrive with the schema export (#71); YouTube text goes under `untrusted` (SEC-5).
"""

from pydantic import BaseModel, ConfigDict


class QuotaStatus(BaseModel):
    """get_quota_status (AUTH-6)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    searches_used: int
    units_used: int
    units_remaining: int
    resets_at: str

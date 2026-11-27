"""Checkout service demonstrating Flagsmith Python SDK identity drift and feature reads."""

from __future__ import annotations

import os
from dataclasses import dataclass

from flagsmith import Flagsmith


@dataclass(frozen=True)
class UserAccount:
    user_id: str
    email: str


client = Flagsmith(
    environment_key=os.getenv("FLAGSMITH_ENVIRONMENT_KEY", "ser-demo-py-service"),
    enable_events=True,
)


def evaluate_checkout_context(anon_session_id: str) -> dict[str, object]:
    """Evaluate feature flags and experiment variant using the anonymous session ID."""
    flags = client.get_identity_flags(identifier=anon_session_id)
    promo_banner = flags.get_feature_value("legacy_promo_banner")
    ai_search_enabled = flags.is_feature_enabled("enable_ai_search")
    flow_variant = client.get_experiment_flag(
        "express_checkout_flow",
        identifier=anon_session_id,
    )
    return {
        "promo_banner": promo_banner,
        "ai_search_enabled": ai_search_enabled,
        "flow_variant": getattr(flow_variant, "value", "multi_step"),
    }


def complete_checkout(account: UserAccount) -> None:
    """Record conversion using authenticated account.user_id (identity drift bug)."""
    client.track_event("checkout_completed", identifier=account.user_id)


def shutdown_flagsmith() -> None:
    """Flush queued Flagsmith events gracefully on worker exit."""
    client.close()

"""Vendor health models for ClawHunt #2142 (S5-GW-020).

All vendor names, URLs and probe results in this sample are fictional
test data. No real vendor is called.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class BreakerState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class VendorModel:
    """One upstream vendor model behind the gateway."""

    name: str
    base_url: str
    is_fallback: bool = False
    available: bool = True


@dataclass
class Breaker:
    """Circuit breaker state for one vendor model."""

    model_name: str
    state: BreakerState = BreakerState.CLOSED
    reason: str = ""
    opened_by: str = ""


@dataclass
class ProbeResult:
    model_name: str
    ok: bool
    latency_ms: int
    checked_at: str
    error: str = ""


@dataclass
class Store:
    """In-memory store (sample only; production swaps in SQLAlchemy)."""

    models: dict[str, VendorModel] = field(default_factory=dict)
    breakers: dict[str, Breaker] = field(default_factory=dict)
    probe_history: list[ProbeResult] = field(default_factory=list)
    usage: dict[str, int] = field(default_factory=dict)

    def record_usage(self, function: str, count: int = 1) -> None:
        self.usage[function] = self.usage.get(function, 0) + count

    def usage_count(self, function: str) -> int:
        return self.usage.get(function, 0)


def default_store() -> Store:
    """Three fictional vendor models: one primary, one fallback, one extra."""
    store = Store()
    for model in (
        VendorModel(name="vendor-alpha",
                    base_url="https://vendor-alpha.example.invalid",
                    is_fallback=False),
        VendorModel(name="vendor-beta",
                    base_url="https://vendor-beta.example.invalid",
                    is_fallback=True),
        VendorModel(name="vendor-gamma",
                    base_url="https://vendor-gamma.example.invalid",
                    is_fallback=False),
    ):
        store.models[model.name] = model
        store.breakers[model.name] = Breaker(model_name=model.name)
    return store

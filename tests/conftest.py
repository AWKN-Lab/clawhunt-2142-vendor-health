"""Shared fixtures for ClawHunt #2142 (S5-GW-020) tests.

All vendor names and probe outcomes are fictional test data.
"""
from __future__ import annotations

import pytest

from src.models import Store, default_store


@pytest.fixture
def store() -> Store:
    return default_store()


def probe_ok(model_name: str) -> tuple[bool, int]:
    return True, 12


def probe_fail(model_name: str) -> tuple[bool, int]:
    return False, 0


def probe_mixed(model_name: str) -> tuple[bool, int]:
    # vendor-alpha down, the rest up.
    if model_name == "vendor-alpha":
        return False, 0
    return True, 9

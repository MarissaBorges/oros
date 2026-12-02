"""Ordered SQLite migrations registry."""

from __future__ import annotations

from .v001_initial_foundation import MIGRATION_V001

ALL_MIGRATIONS = [MIGRATION_V001]

__all__ = ["ALL_MIGRATIONS", "MIGRATION_V001"]

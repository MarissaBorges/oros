"""Ordered SQLite migrations registry."""

from __future__ import annotations

from .v001_initial_foundation import MIGRATION_V001
from .v002_approvals import MIGRATION_V002

ALL_MIGRATIONS = [MIGRATION_V001, MIGRATION_V002]

__all__ = ["ALL_MIGRATIONS", "MIGRATION_V001", "MIGRATION_V002"]

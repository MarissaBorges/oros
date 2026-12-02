"""Versioned prompt catalog backed by the existing prompt repository."""

from __future__ import annotations

import difflib
import re
from pathlib import Path
from typing import Any

from backend.core.protocols import PromptVersionStoreProtocol

PROMPT_ROOT = Path(__file__).resolve().parent.parent / "prompts"
_NAME = re.compile(r"^(core|cognition|personality|modes|templates)/[a-z][a-z0-9_]*$")


class PromptRegistry:
    def __init__(self, store: PromptVersionStoreProtocol, root: Path = PROMPT_ROOT) -> None:
        self._store = store
        self._root = root

    @staticmethod
    def _check_name(name: str) -> str:
        if not _NAME.fullmatch(name):
            raise ValueError("Invalid prompt name")
        return name

    def bundled(self, name: str) -> str:
        path = self._root / f"{self._check_name(name)}.md"
        return path.read_text(encoding="utf-8")

    def current(self, name: str) -> str:
        name = self._check_name(name)
        active = self._store.get_active(name)
        return active["content"] if active else self.bundled(name)

    def active_version(self, name: str) -> str | None:
        active = self._store.get_active(self._check_name(name))
        return active["version"] if active else None

    def register(
        self, name: str, version: str, content: str, *, origin: str,
        justification: str, tests_run: list[str], evaluation_result: dict[str, Any],
        activate: bool = False,
    ) -> dict[str, Any]:
        name = self._check_name(name)
        if not version.strip() or not content.strip() or not origin.strip() or not justification.strip():
            raise ValueError("Prompt version requires content, origin and justification")
        if self._version(name, version) is not None:
            raise ValueError("Prompt version already exists")
        if activate and (not tests_run or evaluation_result.get("passed") is not True):
            raise ValueError("Activation requires passing tests")
        return self._store.save_version(
            prompt_name=name, version=version, content=content, origin=origin,
            justification=justification, tests_run=tests_run,
            evaluation_result=evaluation_result, active=activate,
        )

    def _version(self, name: str, version: str) -> dict[str, Any] | None:
        return next((item for item in self._store.list_versions(name) if item["version"] == version), None)

    def activate(self, name: str, version: str) -> dict[str, Any]:
        name = self._check_name(name)
        record = self._version(name, version)
        if record is None:
            raise KeyError(version)
        if not record["tests_run"] or record["evaluation_result"].get("passed") is not True:
            raise ValueError("Only validated prompt versions can be activated")
        return self._store.activate_version(name, version)

    def compare(self, name: str, old: str, new: str) -> str:
        name = self._check_name(name)
        a, b = self._version(name, old), self._version(name, new)
        if a is None or b is None:
            raise KeyError("Prompt version not found")
        return "".join(difflib.unified_diff(
            a["content"].splitlines(keepends=True), b["content"].splitlines(keepends=True),
            fromfile=old, tofile=new,
        ))

    def rollback(self, name: str) -> dict[str, Any]:
        name = self._check_name(name)
        versions = self._store.list_versions(name)
        active_index = next((i for i, item in enumerate(versions) if item["active"]), None)
        if active_index is None or active_index == 0:
            raise ValueError("No previous active prompt version")
        prior = next((item for item in reversed(versions[:active_index])
                      if item["tests_run"] and item["evaluation_result"].get("passed") is True), None)
        if prior is None:
            raise ValueError("No validated previous version")
        return self._store.activate_version(name, prior["version"])

    def restore_bundled(self, name: str) -> str:
        """Deactivate overrides so the bundled prompt becomes current again."""
        name = self._check_name(name)
        content = self.bundled(name)
        self._store.deactivate_all(name)
        return content

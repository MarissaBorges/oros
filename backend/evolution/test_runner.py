"""Validate a staged candidate in an isolated copy before activation."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yaml

from backend.contracts.evolution import EvolutionChangeSet

from .patch_generator import REPO_ROOT


@dataclass(frozen=True)
class TestReport:
    __test__ = False

    passed: bool
    checks: tuple[str, ...]
    result: str


class TestRunner:
    __test__ = False

    def __init__(
        self,
        *,
        root: Path = REPO_ROOT,
        timeout_seconds: int = 180,
        test_targets: tuple[str, ...] | None = None,
    ) -> None:
        self.root = root
        self.timeout_seconds = timeout_seconds
        self.test_targets = test_targets

    @staticmethod
    def _checks_for(change: EvolutionChangeSet) -> tuple[str, ...]:
        if change.kind == "file":
            return ("python_syntax", "isolated_regression")
        if change.kind == "config":
            return ("config_validation", "isolated_regression")
        if change.target_path == "backend/prompts/core/honesty.md":
            return ("core_honesty_preserved", "prompt_validation", "isolated_regression")
        return ("prompt_validation", "isolated_regression")

    def run(self, change: EvolutionChangeSet) -> TestReport:
        if change.kind == "file":
            try:
                compile(change.candidate_text, change.target_path, "exec")
            except SyntaxError as exc:
                return TestReport(False, ("python_syntax",), f"Syntax error: {exc.msg}")
        if change.target_path == "backend/prompts/core/honesty.md" and change.baseline_text not in change.candidate_text:
            return TestReport(False, ("core_honesty_preserved",), "Core honesty instruction was removed")
        checks = self._checks_for(change)
        with tempfile.TemporaryDirectory(prefix="oros-evolution-") as directory:
            isolated = Path(directory)
            for name in ("backend", "tests", "config", "frontend"):
                source = self.root / name
                if source.exists():
                    shutil.copytree(source, isolated / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            if (self.root / "pyproject.toml").exists():
                shutil.copy2(self.root / "pyproject.toml", isolated / "pyproject.toml")
            if (self.root / "vendor").exists():
                (isolated / "vendor").symlink_to(self.root / "vendor", target_is_directory=True)
            target = isolated / change.target_path
            if change.kind == "config":
                payload = yaml.safe_load(target.read_text(encoding="utf-8"))
                patch = json.loads(change.candidate_text)
                payload["personality"].update(patch["personality"])
                target.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
            else:
                target.write_text(change.candidate_text, encoding="utf-8")
            environment = os.environ.copy()
            environment["PYTHONPATH"] = str(isolated)
            environment["PYTHONDONTWRITEBYTECODE"] = "1"
            environment["OROS_EVOLUTION_ISOLATED_RUN"] = "1"
            command = [sys.executable, "-m", "pytest", "-q", "--ignore=vendor",
                       "--deselect=tests/test_api.py::test_vault_notes_endpoint", "--tb=short"]
            if self.test_targets:
                command.extend(self.test_targets)
            try:
                completed = subprocess.run(command, cwd=isolated, env=environment,
                                           capture_output=True, text=True, timeout=self.timeout_seconds, check=False)
            except subprocess.TimeoutExpired:
                return TestReport(False, checks, "Isolated regression timed out")
            output = (completed.stdout + completed.stderr).strip()
            return TestReport(completed.returncode == 0, checks,
                              f"exit={completed.returncode}; output={output[-1500:]}")

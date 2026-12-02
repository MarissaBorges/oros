"""Stage one explicit candidate against a verified baseline; never execute it."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from backend.cognition.prompt_registry import PromptRegistry
from backend.config.config_manager import ConfigManager
from backend.config.schema import OrosConfig
from backend.contracts.evolution import EvolutionChangeSet, EvolutionStatus
from backend.infrastructure.persistence.repositories.configs import SQLiteConfigRepository
from backend.infrastructure.persistence.repositories.evolution import SQLiteEvolutionProposalRepository
from backend.infrastructure.persistence.repositories.evolution_changes import SQLiteEvolutionChangeSetRepository

from .component_mapper import ComponentMapper, TargetKind
from .feedback_interpreter import FeedbackInterpreter

REPO_ROOT = Path(__file__).resolve().parents[2]
_CONFIG_FIELDS = frozenset({"current_tone", "humor_level", "sarcasm_level", "empathy_level", "formality_level", "energy_level", "interaction_context"})


def digest(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def config_baseline_snapshot(
    config: ConfigManager, config_store: SQLiteConfigRepository, field: str
) -> str:
    """Return canonical JSON representing the current baseline for a personality field."""
    override_key = f"personality.{field}"
    overrides = config_store.list_overrides()
    return json.dumps(
        {
            "key": override_key,
            "effective_value": config.get().personality.model_dump(mode="json")[field],
            "override_present": override_key in overrides,
            "override_value": overrides.get(override_key),
        },
        sort_keys=True,
        ensure_ascii=False,
    )


def safe_target(root: Path, relative: str) -> Path:
    """Reject path traversal and symlinks before touching a code artifact."""
    base = root.resolve()
    path = root / relative
    if path.is_symlink() or path.resolve() != base.joinpath(relative) or not path.is_file():
        raise ValueError("Target must be a regular file under the repository")
    try:
        path.resolve().relative_to(base)
    except ValueError as exc:
        raise ValueError("Target escapes the repository") from exc
    return path


class PatchGenerator:
    def __init__(self, proposals: SQLiteEvolutionProposalRepository,
                 changes: SQLiteEvolutionChangeSetRepository,
                 prompts: PromptRegistry, config: ConfigManager,
                 config_store: SQLiteConfigRepository, *, root: Path = REPO_ROOT) -> None:
        self.proposals = proposals
        self.changes = changes
        self.prompts = prompts
        self.config = config
        self.config_store = config_store
        self.root = root

    def stage(self, proposal_id: str, candidate: str | dict[str, Any]) -> EvolutionChangeSet:
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            raise KeyError(proposal_id)
        if proposal.status != EvolutionStatus.PROPOSED or self.changes.get(proposal_id) is not None:
            raise ValueError("Only a fresh proposal can receive a candidate")
        expected = ComponentMapper().map(FeedbackInterpreter().interpret(proposal.feedback_summary))
        if proposal.target_files != [expected.path] or proposal.target_components != [expected.component]:
            raise ValueError("Proposal target does not match the trusted component map")
        target = safe_target(self.root, expected.path)
        if expected.kind == TargetKind.CONFIG:
            if not isinstance(candidate, dict) or set(candidate) != {"personality"}:
                raise ValueError("Only personality configuration can be staged")
            fields = candidate["personality"]
            if not isinstance(fields, dict) or len(fields) != 1 or not set(fields) <= _CONFIG_FIELDS:
                raise ValueError("Exactly one permitted personality field is required")
            key, value = next(iter(fields.items()))
            current = self.config.get().model_dump(mode="python")
            current["personality"][key] = value
            validated_cfg = OrosConfig.model_validate(current)
            if (
                validated_cfg.personality.model_dump(mode="json")[key]
                == self.config.get().personality.model_dump(mode="json")[key]
            ):
                raise ValueError("Candidate does not change the baseline")
            baseline_text = config_baseline_snapshot(self.config, self.config_store, key)
            candidate_text = json.dumps(candidate, sort_keys=True, ensure_ascii=False)
            version_from = digest(baseline_text)[:12]
        else:
            if not isinstance(candidate, str) or not candidate.strip() or "\x00" in candidate or len(candidate) > 100_000:
                raise ValueError("Candidate must be nonempty bounded UTF-8 text")
            baseline_text = self.prompts.current(expected.path.removeprefix("backend/prompts/").removesuffix(".md")) if expected.kind == TargetKind.PROMPT else target.read_text(encoding="utf-8")
            candidate_text = candidate
            if expected.kind == TargetKind.PROMPT:
                version_from = self.prompts.active_version(expected.path.removeprefix("backend/prompts/").removesuffix(".md"))
            else:
                version_from = digest(baseline_text)[:12]
        if candidate_text == baseline_text:
            raise ValueError("Candidate does not change the baseline")
        change = EvolutionChangeSet(
            proposal_id=proposal.id, target_path=expected.path, kind=expected.kind.value,
            baseline_text=baseline_text, candidate_text=candidate_text,
            baseline_hash=digest(baseline_text), candidate_hash=digest(candidate_text),
            version_from=version_from, version_to=f"evo_{proposal.id}",
        )
        return self.changes.save(change)

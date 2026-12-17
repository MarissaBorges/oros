"""Configurable YAML technical vocabulary for Whisper prompting and post-correction (OROS-F27)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import yaml

from backend.config.config_manager import ConfigManager

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
DEFAULT_VOCABULARY_PATH = (
    _REPO_ROOT / "backend" / "config" / "defaults" / "speech_vocabulary.yaml"
)


@dataclass(frozen=True)
class SpeechVocabulary:
    """Structured technical domain vocabulary loaded from YAML and SpeechConfig."""

    assistants: tuple[str, ...] = ("O.R.O.S.", "OROS")
    projects: tuple[str, ...] = ("NOMOS", "SPECTOR", "Antigravity", "Antigravity CLI", "OpenJarvis")
    tools_and_libraries: tuple[str, ...] = (
        "FastAPI",
        "Django",
        "Pydantic",
        "PyTorch",
        "CTranslate2",
        "Whisper",
        "faster-whisper",
        "PipeWire",
        "Hyprland",
        "Obsidian",
        "SQLite",
        "Ollama",
        "llama.cpp",
        "pytest",
        "pacman",
        "winget",
        "systemd",
        "Sentinel",
        "Guardian",
    )
    dotfiles_and_paths: tuple[str, ...] = (
        ".cache",
        ".config",
        ".local",
        ".venv",
        ".env",
        ".git",
        ".ssh",
    )
    custom_terms: tuple[str, ...] = ()
    hotwords_exclude: tuple[str, ...] = (".cache", "agy", "py")
    phonetic_aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def all_key_terms(self) -> list[str]:
        """Return deduplicated technical terms across all categories."""
        combined = [
            *self.assistants,
            *self.projects,
            *self.tools_and_libraries,
            *self.dotfiles_and_paths,
            *self.custom_terms,
        ]
        seen: set[str] = set()
        out: list[str] = []
        for item in combined:
            clean = str(item).strip()
            if clean and clean.casefold() not in seen:
                seen.add(clean.casefold())
                out.append(clean)
        return out

    def build_initial_prompt(self) -> str:
        """Build a natural PT-BR contextual prompt containing configured technical vocabulary."""
        assistants = ", ".join(self.assistants)
        projects = ", ".join([*self.projects, *self.custom_terms])
        dotfiles = ", ".join(self.dotfiles_and_paths)
        tools = ", ".join(self.tools_and_libraries)
        return (
            f"{assistants}, Senhor. Comandos em Português do Brasil para Linux, Arch Linux e programação. "
            f"Projetos e módulos: {projects}. "
            f"Pastas e dotfiles: {dotfiles}, /tmp, /home/borges/dev, "
            "user.json, app.js, style.css, teste.py, README.md. "
            f"Ferramentas: {tools}, kitty, Python, Git, agy. "
            "Ações: apagar pasta, criar arquivo, limpar cache, abrir terminal, rodar testes, soletrando letras."
        )

    def build_hotwords(self) -> str:
        """Build Whisper hotwords string excluding short collision-prone tokens."""
        excluded = {tok.casefold() for tok in self.hotwords_exclude}
        candidates = [
            "OROS",
            *self.projects,
            *self.dotfiles_and_paths,
            *self.tools_and_libraries,
            *self.custom_terms,
        ]
        seen: set[str] = set()
        selected: list[str] = []
        for term in candidates:
            clean = str(term).strip()
            folded = clean.casefold()
            if not clean or folded in excluded or folded in seen:
                continue
            # Keep single-token or compact hotwords so Whisper decoding stays stable
            if len(clean.split()) <= 2:
                seen.add(folded)
                selected.append(clean)
        return " ".join(selected)

    def phonetic_alias_rules(self) -> list[tuple[re.Pattern[str], str, str]]:
        """Compile conservative word-boundary regexes from ``phonetic_aliases``."""
        rules: list[tuple[re.Pattern[str], str, str]] = []
        for canonical, variants in self.phonetic_aliases.items():
            clean_canon = str(canonical).strip()
            sorted_vars = sorted(
                {str(v).strip() for v in variants if str(v).strip()},
                key=len,
                reverse=True,
            )
            if not clean_canon or not sorted_vars:
                continue
            alternation = "|".join(re.escape(v) for v in sorted_vars)
            pattern = re.compile(rf"(?<!\w)(?:{alternation})(?!\w)", re.IGNORECASE)
            rules.append((pattern, clean_canon, f"vocab_alias:{clean_canon}"))
        return rules


def _resolve_vocab_path(raw_path: str | Path | None) -> Path:
    if raw_path is None:
        return DEFAULT_VOCABULARY_PATH
    cand = Path(raw_path)
    if cand.is_absolute():
        return cand
    return (_REPO_ROOT / cand).resolve()


def load_vocabulary(
    config_manager: ConfigManager | None = None,
    *,
    vocabulary_path: str | Path | None = None,
    extra_terms: Iterable[str] = (),
) -> SpeechVocabulary:
    """Load technical vocabulary YAML merged with SpeechConfig overrides."""
    cfg_speech = config_manager.get().speech if config_manager is not None else None
    resolved_path = _resolve_vocab_path(
        vocabulary_path
        if vocabulary_path is not None
        else (cfg_speech.vocabulary_path if cfg_speech is not None else None)
    )
    data: dict = {}
    if resolved_path.is_file():
        loaded = yaml.safe_load(resolved_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    raw_aliases = data.get("phonetic_aliases") or {}
    aliases: dict[str, tuple[str, ...]] = {}
    if isinstance(raw_aliases, dict):
        for canon, items in raw_aliases.items():
            if isinstance(items, (list, tuple)):
                aliases[str(canon)] = tuple(str(x).strip() for x in items if str(x).strip())

    custom: list[str] = [str(t).strip() for t in extra_terms if str(t).strip()]
    if cfg_speech is not None:
        custom.extend(str(t).strip() for t in cfg_speech.custom_terms if str(t).strip())

    excluded: list[str] = [
        str(t).strip() for t in (data.get("hotwords_exclude") or ()) if str(t).strip()
    ]
    if cfg_speech is not None:
        excluded.extend(str(t).strip() for t in cfg_speech.hotwords_exclude if str(t).strip())

    def _tuple_field(key: str, default: tuple[str, ...]) -> tuple[str, ...]:
        raw = data.get(key)
        if isinstance(raw, (list, tuple)) and raw:
            return tuple(str(x).strip() for x in raw if str(x).strip())
        return default

    base = SpeechVocabulary()
    return SpeechVocabulary(
        assistants=_tuple_field("assistants", base.assistants),
        projects=_tuple_field("projects", base.projects),
        tools_and_libraries=_tuple_field("tools_and_libraries", base.tools_and_libraries),
        dotfiles_and_paths=_tuple_field("dotfiles_and_paths", base.dotfiles_and_paths),
        custom_terms=tuple(dict.fromkeys(custom)),
        hotwords_exclude=tuple(dict.fromkeys(excluded)) or base.hotwords_exclude,
        phonetic_aliases=aliases,
    )

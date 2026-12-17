"""Safe Obsidian/Markdown vault operations for OROS.

This module reuses OpenJarvis's vault integration concept while adding atomic
and path-safe write operations for OROS.
"""

from __future__ import annotations

import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Iterable


TEXT_EXTENSIONS = {".md", ".markdown", ".txt"}
SKIPPED_DIRS = {".obsidian", ".git", ".trash", "node_modules", ".venv", "__pycache__"}

_NOTES_CACHE_LOCK = threading.Lock()
_NOTES_CACHE: dict[tuple[str, str], tuple[float, list[dict]]] = {}
_NOTES_CACHE_TTL = 15.0


def _invalidate_vault_cache(root: Path) -> None:
    root_str = str(root)
    with _NOTES_CACHE_LOCK:
        stale_keys = [key for key in _NOTES_CACHE if key[0] == root_str]
        for key in stale_keys:
            _NOTES_CACHE.pop(key, None)


class VaultError(ValueError):
    pass


class Vault:
    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise VaultError(f"Vault does not exist: {self.root}")

    def _resolve(self, relative_path: str) -> Path:
        if not relative_path or "\x00" in relative_path:
            raise VaultError("Invalid vault path")
        candidate = (self.root / relative_path).resolve()
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise VaultError("Path is outside the vault")
        if any(part in SKIPPED_DIRS for part in candidate.relative_to(self.root).parts):
            raise VaultError("Hidden or system vault directory")
        if candidate.suffix.lower() not in TEXT_EXTENSIONS:
            raise VaultError("Only Markdown and text notes can be edited")
        return candidate

    def _resolve_dir(self, relative_dir: str) -> Path:
        if "\x00" in relative_dir:
            raise VaultError("Invalid vault directory path")
        candidate = (self.root / relative_dir).resolve()
        if candidate != self.root and not candidate.is_relative_to(self.root):
            raise VaultError("Path is outside the vault")
        if any(part in SKIPPED_DIRS for part in candidate.relative_to(self.root).parts):
            raise VaultError("Hidden or system vault directory")
        return candidate

    def list_notes(self, directory: str = "") -> list[dict]:
        base = self._resolve_dir(directory) if directory else self.root
        if not base.is_dir():
            raise VaultError("Directory does not exist")

        cache_key = (str(self.root), str(base))
        now = time.monotonic()
        with _NOTES_CACHE_LOCK:
            cached = _NOTES_CACHE.get(cache_key)
            if cached is not None and (now - cached[0]) < _NOTES_CACHE_TTL:
                return [dict(item) for item in cached[1]]

        notes = []
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS and not d.startswith("."))
            current_dir = Path(dirpath)
            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                path = current_dir / fname
                if path.suffix.lower() not in TEXT_EXTENSIONS:
                    continue
                try:
                    stat = path.stat()
                except OSError:
                    continue
                notes.append({
                    "path": str(path.relative_to(self.root)),
                    "name": path.stem,
                    "size": stat.st_size,
                    "modified": stat.st_mtime,
                })
        notes.sort(key=lambda item: item["path"])

        with _NOTES_CACHE_LOCK:
            _NOTES_CACHE[cache_key] = (now, [dict(item) for item in notes])
        return notes

    def search(self, query: str, limit: int = 20) -> list[dict]:
        terms = [term.casefold() for term in query.split() if term.strip()]
        if not terms:
            raise VaultError("Search query is required")
        matches = []
        for note in self.list_notes():
            path = self.root / note["path"]
            try:
                text = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            folded = text.casefold()
            if all(term in folded for term in terms):
                lines = text.splitlines()
                snippet = next(
                    (line.strip() for line in lines if all(term in line.casefold() for term in terms)),
                    lines[0].strip() if lines else "",
                )
                matches.append({"path": note["path"], "title": note["name"], "snippet": snippet[:500]})
                if len(matches) >= limit:
                    break
        return matches

    def read(self, relative_path: str) -> dict:
        path = self._resolve(relative_path)
        if not path.is_file():
            raise VaultError("Note does not exist")
        return {
            "path": relative_path,
            "content": path.read_text(encoding="utf-8"),
            "obsidian_url": f"obsidian://open?vault={self.root.name}&file={relative_path}",
        }

    def write(self, relative_path: str, content: str, mode: str = "write") -> dict:
        path = self._resolve(relative_path)
        if mode not in {"write", "append"}:
            raise VaultError("Mode must be 'write' or 'append'")
        path.parent.mkdir(parents=True, exist_ok=True)
        previous_bytes = path.read_bytes() if path.exists() else b""
        previous = previous_bytes.decode("utf-8") if mode == "append" else ""
        output = previous + content if mode == "append" else content
        output_bytes = output.encode("utf-8")
        # AUD-05: backup the current content BEFORE replacing it, using the
        # same pattern as knowledge_core (exclusive file + fsync). A failed
        # or wrong write can always be restored from .oros-backups/.
        backup_path: str | None = None
        if path.exists():
            backup_dir = path.parent / ".oros-backups"
            backup_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            candidate = backup_dir / f"{path.stem}-{os.getpid()}.md.bak"
            counter = 0
            while candidate.exists():
                counter += 1
                candidate = backup_dir / f"{path.stem}-{os.getpid()}-{counter}.md.bak"
            fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as backup:
                backup.write(previous_bytes)
                backup.flush()
                os.fsync(backup.fileno())
            backup_path = str(candidate.relative_to(self.root))
        temp = path.with_name(f".{path.name}.oros-{os.getpid()}.tmp")
        try:
            with open(temp, "wb") as handle:
                handle.write(output_bytes)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp, path)
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        # Verify what landed matches what we meant to write (hash check).
        import hashlib as _hashlib
        landed = _hashlib.sha256(path.read_bytes()).hexdigest()
        if landed != _hashlib.sha256(output_bytes).hexdigest():
            raise VaultError("vault write verification failed")
        _invalidate_vault_cache(self.root)
        return {
            "path": str(path.relative_to(self.root)),
            "bytes": len(output_bytes),
            "mode": mode,
            "backup": backup_path,
        }

    def move(self, relative_path: str, destination: str) -> dict:
        source = self._resolve(relative_path)
        target = self._resolve(destination)
        if not source.is_file():
            raise VaultError("Note does not exist")
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
        _invalidate_vault_cache(self.root)
        return {"from": relative_path, "to": destination}

    def delete(self, relative_path: str) -> dict:
        path = self._resolve(relative_path)
        if not path.is_file():
            raise VaultError("Note does not exist")
        trash = self.root / ".trash"
        trash.mkdir(exist_ok=True)
        target = trash / f"{path.stem}-{os.getpid()}{path.suffix}"
        path.rename(target)
        _invalidate_vault_cache(self.root)
        return {"deleted": relative_path, "trash": str(target.relative_to(self.root))}

    def graph(self) -> dict:
        nodes = []
        edges = []
        notes = self.list_notes()
        available = {note["path"][:-3] if note["path"].endswith(".md") else note["path"] for note in notes}
        for note in notes:
            path = note["path"]
            source = path[:-3] if path.endswith(".md") else path
            nodes.append({
                "id": source,
                "label": note["name"],
                "path": path,
                "size": note["size"],
            })
            try:
                text = (self.root / path).read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            for target in re.findall(r"\[\[([^\]|#]+)", text):
                clean = target.strip()
                matches = [item for item in available if item == clean or item.endswith(f"/{clean}") or item.split("/")[-1] == clean]
                for match in matches[:1]:
                    edges.append({"source": source, "target": match})
        return {"ok": True, "nodes": nodes[:3000], "edges": edges[:10000]}

    def frontmatter(self, relative_path: str) -> dict:
        result = self.read(relative_path)
        text = result["content"]
        metadata = {}
        body = text
        if text.startswith("---"):
            end = text.find("\n---", 3)
            if end >= 0:
                raw = text[3:end].strip()
                body = text[end + 4:].lstrip("\r\n")
                for line in raw.splitlines():
                    key, separator, value = line.partition(":")
                    if separator:
                        metadata[key.strip()] = value.strip().strip("'\"")
        return {"ok": True, "path": relative_path, "metadata": metadata, "body": body}

    def auto_links(self, limit: int = 100) -> list[dict]:
        notes = self.list_notes()
        suggestions = []
        for note in notes:
            path = note["path"]
            source_path = self.root / path
            try:
                text = source_path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            words = {word.casefold() for word in re.findall(r"[\wÀ-ÿ]{5,}", text)}
            links = set(re.findall(r"\[\[([^\]|]+)", text))
            for candidate in notes:
                if candidate["path"] == path:
                    continue
                title = candidate["name"]
                if title.casefold() in links or title.casefold() in text.casefold():
                    continue
                if title.casefold() in words:
                    suggestions.append({
                        "source": path,
                        "suggested_target": candidate["path"],
                        "title": title,
                        "reason": "Title appears in note body",
                    })
                    if len(suggestions) >= limit:
                        return suggestions
        return suggestions

    def daily_garden(self) -> dict:
        journal = self.root / "04 Journal" / "01 Diário"
        journal.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        path = journal / f"{now.strftime('%Y-%m-%d')}.md"
        if not path.exists():
            path.write_text(
                f"# Diário {now.strftime('%d/%m/%Y')}\n\n"
                "## Foco\n- \n\n## Concluído\n- \n\n## Tarefas esquecidas\n- \n\n"
                "## Ideias\n- \n",
                encoding="utf-8",
            )
        suggestions = self.auto_links(limit=20)
        return {
            "ok": True,
            "daily_note": str(path.relative_to(self.root)),
            "link_suggestions": suggestions,
        }

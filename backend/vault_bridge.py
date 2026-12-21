"""Django-integrated Obsidian Vault Bridge (tree, rich note metadata, templates, books, bases, canvas, git)."""

from __future__ import annotations

import datetime as dt
import json
import mimetypes
import os
import posixpath
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from django.http import FileResponse, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .guardian import Guardian, canonical_args_digest

_REAL_VAULT_GUARDIAN = Guardian
from .vault import VaultError, _invalidate_vault_cache


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "oros.json"

SKIPPED_DIRS = {
    ".git",
    ".obsidian",
    ".trash",
    ".stfolder",
    ".smart-env",
    ".agents",
    ".appearance",
    ".keep-the-rhythm",
    "node_modules",
    "__pycache__",
    ".venv",
}

ASSET_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf", ".mp4", ".mp3", ".webm"}
RE_WIKILINK = re.compile(r"(?<!!)\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")
RE_INLINE_TAG = re.compile(r"(?<!\S)#([A-Za-zÀ-ÿ0-9_/-]+)")

PT_WEEKDAYS = [
    "Segunda-feira",
    "Terça-feira",
    "Quarta-feira",
    "Quinta-feira",
    "Sexta-feira",
    "Sábado",
    "Domingo",
]
PT_MONTHS = [
    "",
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def _unquote_yaml(val: str) -> str:
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def parse_simple_yaml(raw_yaml: str) -> dict[str, Any]:
    """Minimal safe parser for Obsidian YAML frontmatter without external deps."""
    result: dict[str, Any] = {}
    current_key: str | None = None
    for line in raw_yaml.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if re.match(r"^\s+-\s+", line) and current_key is not None:
            val = _unquote_yaml(re.sub(r"^\s+-\s+", "", line).strip())
            existing = result.get(current_key)
            if not isinstance(existing, list):
                existing = [] if existing in (None, "") else [existing]
            existing.append(val)
            result[current_key] = existing
            continue
        m = re.match(r"^([^:\n]+?):\s*(.*)$", line)
        if not m:
            continue
        key = m.group(1).strip()
        raw_val = m.group(2).strip()
        current_key = key
        if raw_val == "":
            result[key] = ""
        elif raw_val.startswith("[") and raw_val.endswith("]"):
            inner = raw_val[1:-1].strip()
            result[key] = [_unquote_yaml(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
        elif raw_val.lower() == "true":
            result[key] = True
        elif raw_val.lower() == "false":
            result[key] = False
        else:
            result[key] = _unquote_yaml(raw_val)
    return result


def split_frontmatter(content: str) -> tuple[dict[str, Any], str, str]:
    """Return (props_dict, raw_frontmatter_block, body)."""
    normalized = content.replace("\r\n", "\n")
    if not normalized.startswith("---\n"):
        return {}, "", content
    end_idx = normalized.find("\n---", 4)
    if end_idx == -1:
        return {}, "", content
    after = normalized[end_idx + 4 :]
    if after and not after.startswith("\n"):
        return {}, "", content
    raw_yaml = normalized[4:end_idx]
    body = after[1:] if after.startswith("\n") else after
    return parse_simple_yaml(raw_yaml), raw_yaml, body


def update_frontmatter_keys(content: str, updates: dict[str, Any]) -> str:
    """Update or insert scalar keys in YAML frontmatter preserving existing keys and body."""
    normalized = content.replace("\r\n", "\n")
    _props, raw_yaml, body = split_frontmatter(normalized)

    def fmt_val(v: Any) -> str:
        if isinstance(v, bool):
            return "true" if v else "false"
        if v is None or v == "":
            return ""
        s = str(v)
        if re.search(r"[:#\[\]{}]", s):
            return '"' + s.replace('"', '\\"') + '"'
        return s

    if not normalized.startswith("---\n"):
        fm_lines = ["---"]
        for k, v in updates.items():
            fv = fmt_val(v)
            fm_lines.append(f"{k}: {fv}" if fv else f"{k}:")
        fm_lines.append("---")
        return "\n".join(fm_lines) + "\n" + normalized

    lines = raw_yaml.splitlines()
    handled: set[str] = set()
    new_lines: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r"^([^:\n]+?):\s*(.*)$", line)
        if m and not line.startswith(" ") and m.group(1).strip() in updates:
            key = m.group(1).strip()
            handled.add(key)
            fv = fmt_val(updates[key])
            new_lines.append(f"{key}: {fv}" if fv else f"{key}:")
            i += 1
            while i < len(lines) and re.match(r"^\s+-\s+", lines[i]):
                i += 1
            continue
        new_lines.append(line)
        i += 1

    for k, v in updates.items():
        if k not in handled:
            fv = fmt_val(v)
            new_lines.append(f"{k}: {fv}" if fv else f"{k}:")

    return "---\n" + "\n".join(new_lines) + "\n---\n" + body


def extract_tags(props: dict[str, Any], body: str) -> list[str]:
    tags: list[str] = []
    seen: set[str] = set()

    def add_tag(raw: str) -> None:
        t = str(raw).strip().lstrip("#")
        if t and t not in seen:
            seen.add(t)
            tags.append(t)

    raw_tags = props.get("tags")
    if isinstance(raw_tags, list):
        for t in raw_tags:
            add_tag(str(t))
    elif isinstance(raw_tags, str) and raw_tags:
        for t in re.split(r"[\s,]+", raw_tags):
            add_tag(t)

    clean_body = re.sub(r"```[\s\S]*?```", "", body)
    for m in RE_INLINE_TAG.finditer(clean_body):
        add_tag(m.group(1))
    return tags


def extract_links(body: str) -> list[str]:
    links: list[str] = []
    seen: set[str] = set()
    for m in RE_WIKILINK.finditer(body):
        target = m.group(1).strip()
        if target and target not in seen:
            seen.add(target)
            links.append(target)
    return links


def format_moment(dt_obj: dt.datetime, fmt: str) -> str:
    """Convert common Obsidian/Templater moment.js format strings using PT-BR locale."""
    out: list[str] = []
    i = 0
    iso_week = f"{dt_obj.isocalendar()[1]:02d}"
    tokens = [
        ("YYYY", f"{dt_obj.year:04d}"),
        ("yyyy", f"{dt_obj.year:04d}"),
        ("MMMM", PT_MONTHS[dt_obj.month]),
        ("MMM", PT_MONTHS[dt_obj.month][:3]),
        ("MM", f"{dt_obj.month:02d}"),
        ("DD", f"{dt_obj.day:02d}"),
        ("dddd", PT_WEEKDAYS[dt_obj.weekday()]),
        ("ddd", PT_WEEKDAYS[dt_obj.weekday()][:3]),
        ("HH", f"{dt_obj.hour:02d}"),
        ("mm", f"{dt_obj.minute:02d}"),
        ("ss", f"{dt_obj.second:02d}"),
        ("SSS", f"{dt_obj.microsecond // 1000:03d}"),
        ("ww", iso_week),
        ("WW", iso_week),
        ("M", str(dt_obj.month)),
        ("D", str(dt_obj.day)),
    ]
    while i < len(fmt):
        if fmt[i] == "[":
            end = fmt.find("]", i + 1)
            if end != -1:
                out.append(fmt[i + 1 : end])
                i = end + 1
                continue
        matched = False
        for tok, rep in tokens:
            if fmt.startswith(tok, i):
                out.append(rep)
                i += len(tok)
                matched = True
                break
        if not matched:
            out.append(fmt[i])
            i += 1
    return "".join(out)


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|]+', " ", name).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned or "Sem Titulo"


class VaultBridgeService:
    """Thread-safe controller for vault indexing, reads/writes, templates, books, bases, canvas and git."""

    def __init__(self, vault_root: Path) -> None:
        self.root = vault_root.expanduser().resolve()
        if not self.root.is_dir():
            raise VaultError(f"Vault does not exist: {self.root}")
        self._index_lock = threading.RLock()
        self._git_lock = threading.Lock()
        self._cache_ts = 0.0
        self._cache_data: dict[str, Any] | None = None

        git_cfg = self._read_plugin_json("obsidian-git")
        interval = int(git_cfg.get("autoSaveInterval") or 0)
        self.auto_backup: dict[str, Any] = {
            "enabled": interval > 0 and self.is_git_repo(),
            "intervalMinutes": interval if interval > 0 else 10,
            "autoPush": bool(int(git_cfg.get("autoPushInterval") or 0) > 0),
            "pullBeforePush": bool(git_cfg.get("pullBeforePush", True)),
            "commitTemplate": str(git_cfg.get("commitMessage") or "vault backup: {{date}}"),
            "commitDateFormat": str(git_cfg.get("commitDateFormat") or "DD-MM-YYYY HH:mm:ss"),
            "lastRun": None,
            "lastResult": "Aguardando ciclo",
            "nextRun": None,
        }

    def safe_path(self, rel_path: str) -> Path:
        raw = urllib.parse.unquote(str(rel_path or "")).strip()
        if not raw or "\x00" in raw:
            raise ValueError("Caminho inválido")
        clean = raw.lstrip("/")
        target = (self.root / clean).resolve()
        if target != self.root and not target.is_relative_to(self.root):
            raise PermissionError("Caminho fora do vault")
        if target == self.root:
            raise ValueError("Caminho aponta para a raiz do vault")
        if any(part in {".git", ".obsidian"} for part in target.relative_to(self.root).parts):
            raise PermissionError("Diretório de sistema protegido")
        return target

    def _read_plugin_json(self, plugin_id: str) -> dict[str, Any]:
        p = self.root / ".obsidian" / "plugins" / plugin_id / "data.json"
        if not p.exists():
            return {}
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _read_community_plugins(self) -> list[str]:
        p = self.root / ".obsidian" / "community-plugins.json"
        if not p.exists():
            return []
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            return [str(x) for x in data] if isinstance(data, list) else []
        except Exception:
            return []

    def invalidate(self) -> None:
        with self._index_lock:
            self._cache_ts = 0.0
            self._cache_data = None
        _invalidate_vault_cache(self.root)

    def get_index(self, force: bool = False) -> dict[str, Any]:
        with self._index_lock:
            now = time.time()
            if not force and self._cache_data is not None and (now - self._cache_ts) < 8.0:
                return self._cache_data

            files: list[dict[str, Any]] = []
            folders_set: set[str] = set()
            by_stem: dict[str, str] = {}
            by_name: dict[str, str] = {}
            counts = {"md": 0, "canvas": 0, "base": 0, "templates": 0, "books": 0, "assets": 0}

            for dirpath, dirnames, filenames in os.walk(self.root):
                dirnames[:] = sorted(d for d in dirnames if d not in SKIPPED_DIRS and not d.startswith("."))
                rel_dir = Path(dirpath).relative_to(self.root)
                rel_dir_str = "." if rel_dir == Path(".") else rel_dir.as_posix()
                if rel_dir_str != ".":
                    folders_set.add(rel_dir_str)

                for fname in sorted(filenames):
                    if fname.startswith("."):
                        continue
                    full = Path(dirpath) / fname
                    rel_path = full.relative_to(self.root).as_posix()
                    ext = full.suffix.lower()
                    stat = full.stat()
                    lower_name = fname.lower()
                    lower_stem = full.stem.lower()
                    if lower_name not in by_name:
                        by_name[lower_name] = rel_path
                    if lower_stem not in by_stem and ext == ".md":
                        by_stem[lower_stem] = rel_path

                    if ext == ".md":
                        counts["md"] += 1
                        if rel_path.startswith("Templates/"):
                            counts["templates"] += 1
                        try:
                            raw = full.read_text(encoding="utf-8", errors="ignore")
                        except Exception:
                            raw = ""
                        props, _raw_fm, body = split_frontmatter(raw)
                        tags = extract_tags(props, body)
                        links = extract_links(body)
                        if "livros" in tags and not rel_path.startswith("Templates/"):
                            counts["books"] += 1
                        files.append(
                            {
                                "path": rel_path,
                                "name": fname,
                                "stem": full.stem,
                                "folder": rel_dir_str,
                                "ext": ext,
                                "mtime": int(stat.st_mtime),
                                "size": stat.st_size,
                                "title": str(props.get("titulo") or full.stem),
                                "tags": tags,
                                "status": str(props.get("status") or ""),
                                "links": links,
                                "frontmatter": props,
                            }
                        )
                    elif ext in {".canvas", ".base"}:
                        counts["canvas" if ext == ".canvas" else "base"] += 1
                        files.append(
                            {
                                "path": rel_path,
                                "name": fname,
                                "stem": full.stem,
                                "folder": rel_dir_str,
                                "ext": ext,
                                "mtime": int(stat.st_mtime),
                                "size": stat.st_size,
                                "title": full.stem,
                                "tags": [],
                                "status": "",
                                "links": [],
                                "frontmatter": {},
                            }
                        )
                    elif ext in ASSET_EXTS:
                        counts["assets"] += 1

            data = {
                "vaultName": self.root.name,
                "vaultPath": str(self.root),
                "folders": sorted(folders_set),
                "files": files,
                "counts": counts,
                "byStem": by_stem,
                "byName": by_name,
            }
            self._cache_data = data
            self._cache_ts = now
            return data

    def resolve_note_path(self, ref: str) -> Path:
        clean = urllib.parse.unquote(str(ref or "")).strip()
        if not clean or "\x00" in clean:
            raise FileNotFoundError("Referência vazia")
        clean = clean.split("#", 1)[0].strip()
        candidate = clean if clean.endswith(".md") or "." in posixpath.basename(clean) else f"{clean}.md"
        direct = (self.root / candidate.lstrip("/")).resolve()
        if direct != self.root and not direct.is_relative_to(self.root):
            raise PermissionError("Caminho fora do vault")
        if any(part in {".git", ".obsidian"} for part in direct.relative_to(self.root).parts):
            raise PermissionError("Diretório de sistema protegido")
        if direct.exists() and direct.is_file():
            return direct
        idx = self.get_index()
        key_name = posixpath.basename(clean).lower()
        key_md = key_name if key_name.endswith(".md") else f"{key_name}.md"
        found = idx["byName"].get(key_md) or idx["byName"].get(key_name) or idx["byStem"].get(key_name)
        if found:
            return self.safe_path(found)
        raise FileNotFoundError(f"Nota não encontrada: {ref}")

    def resolve_asset_path(self, ref: str) -> Path:
        clean = urllib.parse.unquote(str(ref or "")).strip().lstrip("/")
        if not clean or "\x00" in clean:
            raise FileNotFoundError("Asset vazio")
        direct = (self.root / clean).resolve()
        if direct != self.root and not direct.is_relative_to(self.root):
            raise PermissionError("Caminho fora do vault")
        if any(part in {".git", ".obsidian"} for part in direct.relative_to(self.root).parts):
            raise PermissionError("Diretório de sistema protegido")
        if direct.exists() and direct.is_file():
            return direct
        idx = self.get_index()
        base = posixpath.basename(clean).lower()
        found = idx["byName"].get(base)
        if found:
            return self.safe_path(found)
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRS]
            for fn in filenames:
                if fn.lower() == base:
                    p = (Path(dirpath) / fn).resolve()
                    if p.is_relative_to(self.root):
                        return p
        raise FileNotFoundError(f"Asset não encontrado: {ref}")

    def get_info(self) -> dict[str, Any]:
        idx = self.get_index()
        tpl_cfg = self._read_plugin_json("templater-obsidian")
        book_cfg = self._read_plugin_json("obsidian-book-search-plugin")
        git_cfg = self._read_plugin_json("obsidian-git")
        pretty_cfg = self._read_plugin_json("pretty-properties")
        return {
            "connected": True,
            "vaultName": self.root.name,
            "vaultPath": str(self.root),
            "counts": idx["counts"],
            "plugins": self._read_community_plugins(),
            "folderTemplates": tpl_cfg.get("folder_templates", []),
            "templatesFolder": tpl_cfg.get("templates_folder", "Templates"),
            "booksConfig": {
                "folder": book_cfg.get("folder", "03 Estudos/Livros"),
                "templateFile": book_cfg.get("templateFile", "Templates/tpl livros.md"),
            },
            "hiddenProperties": pretty_cfg.get("hiddenProperties", ["banner_position", "cssclasses"]),
            "gitConfig": {
                "isRepo": self.is_git_repo(),
                "autoSaveInterval": git_cfg.get("autoSaveInterval", 10),
                "commitMessage": git_cfg.get("commitMessage", "vault backup: {{date}}"),
            },
            "autoBackup": self.auto_backup,
        }

    def read_note(self, ref: str) -> dict[str, Any]:
        p = self.resolve_note_path(ref)
        rel = p.relative_to(self.root).as_posix()
        content = p.read_text(encoding="utf-8", errors="ignore")
        props, _raw_fm, body = split_frontmatter(content)
        tags = extract_tags(props, body)
        links = extract_links(body)
        idx = self.get_index()
        stem_lower = p.stem.lower()
        backlinks = [
            {"path": f["path"], "title": f["title"], "folder": f["folder"]}
            for f in idx["files"]
            if f["ext"] == ".md"
            and f["path"] != rel
            and any(lnk.lower() == stem_lower or lnk.lower() == rel[:-3].lower() for lnk in f["links"])
        ]
        obs_url = f"obsidian://open?vault={urllib.parse.quote(self.root.name)}&file={urllib.parse.quote(rel)}"
        return {
            "ok": True,
            "path": rel,
            "name": p.name,
            "stem": p.stem,
            "folder": "." if p.parent == self.root else p.parent.relative_to(self.root).as_posix(),
            "content": content,
            "mtime": int(p.stat().st_mtime),
            "frontmatter": props,
            "tags": tags,
            "links": links,
            "backlinks": backlinks,
            "obsidianUrl": obs_url,
            "obsidian_url": obs_url,
        }

    def write_note(
        self, rel_path: str, content: str, *, create_only: bool = False, mode: str = "write"
    ) -> dict[str, Any]:
        if mode not in {"write", "append"}:
            raise ValueError("Mode must be 'write' or 'append'")
        if not rel_path.endswith(".md") and not rel_path.endswith(".markdown") and not rel_path.endswith(".txt"):
            rel_path = f"{rel_path}.md"
        target = self.safe_path(rel_path)
        if create_only and target.exists():
            raise FileExistsError(f"Arquivo já existe: {rel_path}")
        target.parent.mkdir(parents=True, exist_ok=True)
        previous = target.read_text(encoding="utf-8") if target.exists() and mode == "append" else ""
        output = previous + content if mode == "append" else content
        temp = target.with_name(f".{target.name}.oros-{os.getpid()}.tmp")
        temp.write_text(output, encoding="utf-8")
        os.replace(temp, target)
        self.invalidate()
        rel = target.relative_to(self.root).as_posix()
        return {
            "ok": True,
            "path": rel,
            "bytes": len(output.encode("utf-8")),
            "mode": mode,
            "mtime": int(target.stat().st_mtime),
        }

    def trash_note(self, rel_path: str) -> dict[str, Any]:
        target = self.safe_path(rel_path)
        if not target.exists():
            raise FileNotFoundError(f"Não encontrado: {rel_path}")
        rel = target.relative_to(self.root).as_posix()
        trash_dir = self.root / ".trash"
        trash_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        dest = trash_dir / f"{stamp}_{target.name}"
        shutil.move(str(target), str(dest))
        self.invalidate()
        return {
            "ok": True,
            "deleted": rel,
            "trashedTo": dest.relative_to(self.root).as_posix(),
        }

    def list_templates(self) -> list[dict[str, Any]]:
        tpl_cfg = self._read_plugin_json("templater-obsidian")
        tpl_folder = tpl_cfg.get("templates_folder") or "Templates"
        tdir = self.safe_path(tpl_folder)
        if not tdir.exists():
            return []

        smart_folders = {
            "tpl nota.md": "00 Entrada",
            "tpl projetos.md": "01 Projetos",
            "tpl livros.md": "03 Estudos/Livros",
            "tpl cursos.md": "03 Estudos",
            "tpl disciplinas.md": "03 Estudos",
            "tpl diario.md": "04 Journal/01 Diário",
            "tpl semanal.md": "04 Journal/02 Semanal",
        }
        items: list[dict[str, Any]] = []
        for p in sorted(tdir.rglob("*.md")):
            rel = p.relative_to(self.root).as_posix()
            raw = p.read_text(encoding="utf-8", errors="ignore")
            is_block = "/blocos/" in rel or rel.startswith(f"{tpl_folder}/blocos/")
            default_folder = smart_folders.get(p.name.lower(), "00 Entrada")
            m_move = re.search(r'tp\.file\.move\(\s*["\']/?([^"\']+)["\']', raw)
            if m_move:
                moved = m_move.group(1).strip().strip("/")
                if moved:
                    default_folder = moved
            vars_found = sorted(set(re.findall(r"\{\{([a-zA-Z0-9_]+)\}\}", raw)))
            items.append(
                {
                    "path": rel,
                    "name": p.stem,
                    "filename": p.name,
                    "isBlock": is_block,
                    "defaultFolder": default_folder,
                    "variables": vars_found,
                    "preview": "\n".join(raw.splitlines()[:14]),
                }
            )
        items.sort(key=lambda x: (1 if x["isBlock"] else 0, x["name"].lower()))
        return items

    def create_from_template(
        self, template_path: str, title: str, folder: str | None = None, custom_vars: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        tpl_file = self.safe_path(template_path)
        if not tpl_file.exists():
            raise FileNotFoundError(f"Template não encontrado: {template_path}")
        raw = tpl_file.read_text(encoding="utf-8", errors="ignore")
        now = dt.datetime.now()
        clean_title = sanitize_filename(title)
        vars_map = dict(custom_vars or {})
        vars_map.setdefault("title", clean_title)
        vars_map.setdefault("date", now.strftime("%d-%m-%Y"))
        vars_map.setdefault("time", now.strftime("%H:%M"))

        target_folder = (folder or "").strip().strip("/")
        m_move = re.search(r'tp\.file\.move\(\s*["\']/?([^"\']+)["\']', raw)
        if not target_folder:
            if m_move:
                target_folder = m_move.group(1).strip().strip("/")
            else:
                target_folder = next(
                    (t["defaultFolder"] for t in self.list_templates() if t["path"] == template_path),
                    "00 Entrada",
                )

        def repl_tp_date(match: re.Match[str]) -> str:
            fmt = match.group(1) or "DD-MM-YYYY"
            return format_moment(now, fmt)

        text = raw
        text = re.sub(r'<%[-_]?\s*tp\.date\.now\(\s*["\']([^"\']*)["\']\s*\)\s*[-_]?%>', repl_tp_date, text)
        text = re.sub(r'<%[-_]?\s*tp\.file\.creation_date\(\s*["\']([^"\']*)["\']\s*\)\s*[-_]?%>', repl_tp_date, text)
        text = re.sub(r"<%[-_]?\s*tp\.file\.title\s*[-_]?%>", clean_title, text)
        text = re.sub(r"<%\*[\s\S]*?%>", "", text)

        for k, v in vars_map.items():
            text = text.replace(f"{{{{{k}}}}}", str(v if v is not None else ""))

        text = re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"

        dest_dir = self.safe_path(target_folder) if target_folder else self.root
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / f"{clean_title}.md"
        counter = 2
        while dest.exists():
            dest = dest_dir / f"{clean_title} ({counter}).md"
            counter += 1
        dest.write_text(text, encoding="utf-8")
        self.invalidate()
        rel = dest.relative_to(self.root).as_posix()
        return {
            "ok": True,
            "path": rel,
            "content": text,
            "mtime": int(dest.stat().st_mtime),
        }

    def list_books(self) -> dict[str, Any]:
        book_cfg = self._read_plugin_json("obsidian-book-search-plugin")
        book_folder = book_cfg.get("folder") or "03 Estudos/Livros"
        idx = self.get_index()
        books: list[dict[str, Any]] = []
        for f in idx["files"]:
            if f["ext"] != ".md" or f["path"].startswith("Templates/"):
                continue
            is_book = f["path"].startswith(f"{book_folder}/") or ("livros" in f["tags"])
            if not is_book:
                continue
            fm = f.get("frontmatter") or {}
            cover = str(fm.get("capa") or "")
            books.append(
                {
                    "path": f["path"],
                    "title": str(fm.get("titulo") or f["stem"]),
                    "author": str(fm.get("autor") or "Autor não informado"),
                    "category": str(fm.get("categoria") or "Geral"),
                    "published": str(fm.get("publicado") or ""),
                    "totalPages": str(fm.get("total de paginas") or ""),
                    "cover": cover,
                    "startDate": str(fm.get("data inicio") or ""),
                    "endDate": str(fm.get("data fim") or ""),
                    "bought": bool(fm.get("comprado")) if fm.get("comprado") != "" else False,
                    "status": str(fm.get("status") or "a ler").lower(),
                    "mtime": f["mtime"],
                }
            )
        books.sort(key=lambda b: ({"lendo": 0, "a ler": 1, "lido": 2}.get(b["status"], 3), b["title"].lower()))
        return {
            "folder": book_folder,
            "templateFile": book_cfg.get("templateFile") or "Templates/tpl livros.md",
            "books": books,
        }

    def update_book_status(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        p = self.safe_path(path)
        if not p.exists():
            raise FileNotFoundError(f"Livro não encontrado: {path}")
        raw = p.read_text(encoding="utf-8", errors="ignore")
        updates: dict[str, Any] = {}
        if "status" in payload and payload["status"] is not None:
            updates["status"] = str(payload["status"]).strip()
        if "dataInicio" in payload:
            updates["data inicio"] = payload["dataInicio"]
        if "dataFim" in payload:
            updates["data fim"] = payload["dataFim"]
        if "comprado" in payload:
            updates["comprado"] = bool(payload["comprado"])
        if updates:
            new_raw = update_frontmatter_keys(raw, updates)
            p.write_text(new_raw, encoding="utf-8")
            self.invalidate()
        return {"ok": True, "path": p.relative_to(self.root).as_posix(), "updates": updates}

    def search_books_online(self, query: str) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return []
        book_cfg = self._read_plugin_json("obsidian-book-search-plugin")
        api_key = str(book_cfg.get("apiKey") or "").strip()
        items: list[dict[str, Any]] = []

        try:
            params = {"q": q, "maxResults": "8"}
            if api_key:
                params["key"] = api_key
            url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params)
            req = urllib.request.Request(url, headers={"User-Agent": "OROS-Vault-Bridge/1.0"})
            with urllib.request.urlopen(req, timeout=8) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                for vol in data.get("items", []):
                    vi = vol.get("volumeInfo", {})
                    img = vi.get("imageLinks", {})
                    cover = img.get("thumbnail") or img.get("smallThumbnail") or ""
                    items.append(
                        {
                            "title": vi.get("title") or "Sem Título",
                            "author": ", ".join(vi.get("authors") or []) or "Autor desconhecido",
                            "categories": ", ".join(vi.get("categories") or []) or "Geral",
                            "publishDate": vi.get("publishedDate") or "",
                            "totalPage": str(vi.get("pageCount") or ""),
                            "coverUrl": cover,
                            "description": (vi.get("description") or "").replace("\n", " ")[:480],
                        }
                    )
        except Exception:
            items = []

        if not items:
            try:
                url = "https://openlibrary.org/search.json?" + urllib.parse.urlencode({"q": q, "limit": "8"})
                req = urllib.request.Request(url, headers={"User-Agent": "OROS-Vault-Bridge/1.0"})
                with urllib.request.urlopen(req, timeout=8) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    for doc in data.get("docs", [])[:8]:
                        cover_i = doc.get("cover_i")
                        cover = f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg" if cover_i else ""
                        items.append(
                            {
                                "title": doc.get("title") or "Sem Título",
                                "author": ", ".join(doc.get("author_name") or []) or "Autor desconhecido",
                                "categories": ", ".join((doc.get("subject") or [])[:2]) or "Geral",
                                "publishDate": str(doc.get("first_publish_year") or ""),
                                "totalPage": str(doc.get("number_of_pages_median") or ""),
                                "coverUrl": cover,
                                "description": "",
                            }
                        )
            except Exception:
                pass

        return items

    def list_bases(self) -> list[dict[str, Any]]:
        idx = self.get_index()
        bases: list[dict[str, Any]] = []
        for f in idx["files"]:
            if f["ext"] != ".base":
                continue
            p = self.safe_path(f["path"])
            raw = p.read_text(encoding="utf-8", errors="ignore")
            in_folders = re.findall(r'file\.inFolder\(\s*["\']([^"\']+)["\']\s*\)', raw)
            req_tags = re.findall(r'file\.(?:hasTag|tags\.contains)\(\s*["\']([^"\']+)["\']\s*\)', raw)
            columns: list[str] = []
            m_ord = re.search(r"order:\s*\n((?:\s+-\s+.+\n?)+)", raw)
            if m_ord:
                columns = [re.sub(r"^\s+-\s+", "", ln).strip() for ln in m_ord.group(1).splitlines() if ln.strip()]
            if not columns:
                columns = ["titulo", "status", "tags"]

            matched_rows: list[dict[str, Any]] = []
            for note in idx["files"]:
                if note["ext"] != ".md" or note["path"].startswith("Templates/"):
                    continue
                if in_folders and not any(note["folder"] == fld or note["folder"].startswith(fld + "/") for fld in in_folders):
                    continue
                if req_tags and not all(rt.lstrip("#") in note["tags"] for rt in req_tags):
                    continue
                fm = note.get("frontmatter") or {}
                row = {"path": note["path"], "title": note["title"], "folder": note["folder"], "fields": {}}
                for col in columns:
                    if col == "tags":
                        row["fields"][col] = ", ".join(note["tags"])
                    else:
                        row["fields"][col] = fm.get(col, "")
                if fm.get("capa"):
                    row["cover"] = fm.get("capa")
                matched_rows.append(row)

            bases.append(
                {
                    "path": f["path"],
                    "name": f["stem"],
                    "folder": f["folder"],
                    "filters": {"folders": in_folders, "tags": req_tags},
                    "columns": columns,
                    "rows": matched_rows[:120],
                    "raw": raw,
                }
            )
        return bases

    def get_canvas(self, path: str | None = None) -> dict[str, Any]:
        idx = self.get_index()
        canvases = [f for f in idx["files"] if f["ext"] == ".canvas"]
        target_path = path or (canvases[0]["path"] if canvases else "")
        if not target_path:
            return {"files": [], "current": None}
        p = self.safe_path(target_path)
        data = json.loads(p.read_text(encoding="utf-8", errors="ignore") or "{}")
        return {
            "files": [{"path": c["path"], "name": c["stem"], "folder": c["folder"]} for c in canvases],
            "current": {
                "path": p.relative_to(self.root).as_posix(),
                "name": p.stem,
                "nodes": data.get("nodes", []),
                "edges": data.get("edges", []),
            },
        }

    def save_canvas(self, path: str, nodes: list[Any], edges: list[Any]) -> dict[str, Any]:
        p = self.safe_path(path)
        if p.suffix.lower() != ".canvas":
            raise ValueError("Arquivo precisa ser .canvas")
        payload = {"nodes": nodes, "edges": edges}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, indent="\t", ensure_ascii=False), encoding="utf-8")
        self.invalidate()
        return {"ok": True, "path": p.relative_to(self.root).as_posix()}

    def is_git_repo(self) -> bool:
        return (self.root / ".git").exists()

    def _run_git(self, args: list[str], timeout: int = 20) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
        )

    def git_status(self) -> dict[str, Any]:
        if not self.is_git_repo():
            return {"isRepo": False, "autoBackup": self.auto_backup}
        res = self._run_git(["status", "--porcelain=v1", "-b"])
        lines = res.stdout.splitlines()
        branch = "main"
        ahead = 0
        behind = 0
        files: list[dict[str, str]] = []
        for idx_ln, ln in enumerate(lines):
            if idx_ln == 0 and ln.startswith("## "):
                header = ln[3:]
                branch = header.split("...", 1)[0].split(" ", 1)[0]
                m_ah = re.search(r"ahead (\d+)", header)
                m_bh = re.search(r"behind (\d+)", header)
                ahead = int(m_ah.group(1)) if m_ah else 0
                behind = int(m_bh.group(1)) if m_bh else 0
                continue
            if len(ln) >= 4:
                st = ln[:2].strip() or "M"
                fpath = ln[3:].strip().strip('"')
                if " -> " in fpath:
                    fpath = fpath.split(" -> ", 1)[1]
                files.append({"status": st, "path": fpath})
        return {
            "isRepo": True,
            "branch": branch,
            "ahead": ahead,
            "behind": behind,
            "clean": len(files) == 0,
            "files": files,
            "autoBackup": self.auto_backup,
        }

    def git_log(self, limit: int = 30) -> list[dict[str, str]]:
        if not self.is_git_repo():
            return []
        res = self._run_git(["log", f"-n{limit}", "--pretty=format:%H%x1f%h%x1f%ai%x1f%ar%x1f%s"])
        commits: list[dict[str, str]] = []
        for ln in res.stdout.splitlines():
            parts = ln.split("\x1f")
            if len(parts) >= 5:
                commits.append(
                    {
                        "hash": parts[0],
                        "shortHash": parts[1],
                        "date": parts[2][:19],
                        "relative": parts[3],
                        "message": parts[4],
                    }
                )
        return commits

    def git_diff(self, path: str | None = None, commit: str | None = None) -> dict[str, str]:
        if not self.is_git_repo():
            return {"diff": "Vault não é um repositório Git."}
        if commit:
            if not re.fullmatch(r"[0-9a-fA-F]{6,40}", commit):
                raise ValueError("Hash de commit inválido")
            res = self._run_git(["show", "--stat", "--patch", commit])
            return {"diff": (res.stdout or res.stderr)[:100000]}
        if path:
            res = self._run_git(["diff", "HEAD", "--", path])
            out = res.stdout
            if not out.strip():
                try:
                    p = self.safe_path(path)
                    if p.is_file() and p.stat().st_size < 120000:
                        preview = p.read_text(encoding="utf-8", errors="replace")
                        out = f"--- Novo arquivo não rastreado: {path} ---\n" + "\n".join(
                            f"+ {ln}" for ln in preview.splitlines()[:400]
                        )
                except Exception:
                    out = res.stderr or "(Sem diff textual disponível)"
            return {"diff": out[:100000]}
        res = self._run_git(["diff", "HEAD"])
        return {"diff": (res.stdout or "Sem alterações pendentes no working tree.")[:100000]}

    def git_commit(self, message: str | None = None, push: bool = False, source: str = "manual") -> dict[str, Any]:
        if not self.is_git_repo():
            return {"ok": False, "error": "Vault não possui repositório Git"}
        with self._git_lock:
            st = self._run_git(["status", "--porcelain"])
            if not st.stdout.strip():
                return {"ok": True, "nothingToCommit": True, "status": self.git_status()}

            msg = (message or "").strip()
            if not msg:
                tpl = str(self.auto_backup.get("commitTemplate") or "vault backup: {{date}}")
                date_fmt = str(self.auto_backup.get("commitDateFormat") or "DD-MM-YYYY HH:mm:ss")
                msg = tpl.replace("{{date}}", format_moment(dt.datetime.now(), date_fmt))

            add_res = self._run_git(["add", "-A"])
            if add_res.returncode != 0:
                return {"ok": False, "error": add_res.stderr.strip()}

            cmt_res = self._run_git(["commit", "-m", msg])
            if cmt_res.returncode != 0:
                return {"ok": False, "error": (cmt_res.stderr or cmt_res.stdout).strip()}

            short_res = self._run_git(["rev-parse", "--short", "HEAD"])
            short_hash = short_res.stdout.strip()
            push_out = ""
            if push:
                sync_res = self._git_sync_unlocked("push")
                push_out = sync_res.get("output", "")
                if not sync_res.get("ok"):
                    return {
                        "ok": False,
                        "shortHash": short_hash,
                        "commitOutput": cmt_res.stdout.strip(),
                        "error": sync_res.get("error", "Falha no push"),
                        "status": self.git_status(),
                    }

            if source == "manual":
                self.auto_backup["lastRun"] = dt.datetime.now().isoformat(timespec="seconds")
                self.auto_backup["lastResult"] = f"Commit manual ({short_hash})"

            return {
                "ok": True,
                "shortHash": short_hash,
                "message": msg,
                "commitOutput": cmt_res.stdout.strip(),
                "pushOutput": push_out,
                "status": self.git_status(),
            }

    def _git_sync_unlocked(self, action: str) -> dict[str, Any]:
        outputs: list[str] = []
        if action in ("pull", "sync") or (action == "push" and self.auto_backup.get("pullBeforePush", True)):
            r_pull = self._run_git(["pull", "--no-rebase", "--no-edit"], timeout=25)
            outputs.append(r_pull.stdout.strip() or r_pull.stderr.strip())
            if r_pull.returncode != 0:
                return {"ok": False, "error": "\n".join(outputs), "status": self.git_status()}
        if action in ("push", "sync"):
            r_push = self._run_git(["push"], timeout=25)
            outputs.append(r_push.stdout.strip() or r_push.stderr.strip())
            if r_push.returncode != 0:
                return {"ok": False, "error": "\n".join(outputs), "status": self.git_status()}
        return {"ok": True, "output": "\n".join(o for o in outputs if o), "status": self.git_status()}

    def git_sync(self, action: str) -> dict[str, Any]:
        if not self.is_git_repo():
            return {"ok": False, "error": "Vault não possui repositório Git"}
        with self._git_lock:
            return self._git_sync_unlocked(action)

    def update_git_config(self, payload: dict[str, Any]) -> dict[str, Any]:
        if "enabled" in payload:
            self.auto_backup["enabled"] = bool(payload["enabled"])
        if "intervalMinutes" in payload:
            self.auto_backup["intervalMinutes"] = max(1, min(180, int(payload["intervalMinutes"])))
        if "autoPush" in payload:
            self.auto_backup["autoPush"] = bool(payload["autoPush"])
        if "commitTemplate" in payload and str(payload["commitTemplate"]).strip():
            self.auto_backup["commitTemplate"] = str(payload["commitTemplate"]).strip()
        return {"ok": True, "autoBackup": self.auto_backup}


_SERVICES_LOCK = threading.Lock()
_SERVICES_BY_ROOT: dict[str, VaultBridgeService] = {}


def _resolve_vault_root() -> Path:
    env_override = os.getenv("OROS_VAULT_PATH", "").strip()
    if env_override:
        return Path(env_override).expanduser().resolve()
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return Path(cfg["vault"]).expanduser().resolve()


def get_vault_service() -> VaultBridgeService:
    root = _resolve_vault_root()
    key = str(root)
    with _SERVICES_LOCK:
        svc = _SERVICES_BY_ROOT.get(key)
        if svc is None:
            svc = VaultBridgeService(root)
            _SERVICES_BY_ROOT[key] = svc
        return svc


def _json_body(request) -> dict[str, Any]:
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _error_response(exc: Exception) -> JsonResponse:
    if isinstance(exc, PermissionError):
        return JsonResponse({"ok": False, "error": str(exc)}, status=403)
    if isinstance(exc, FileNotFoundError):
        return JsonResponse({"ok": False, "error": str(exc)}, status=404)
    if isinstance(exc, FileExistsError):
        return JsonResponse({"ok": False, "error": str(exc)}, status=409)
    return JsonResponse({"ok": False, "error": str(exc)}, status=400)


def vault_info(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse(get_vault_service().get_info())
    except (VaultError, OSError, PermissionError, ValueError) as exc:
        return JsonResponse({"connected": False, "error": str(exc)}, status=400)


def vault_tree(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        force = request.GET.get("refresh") == "1"
        idx = get_vault_service().get_index(force=force)
        return JsonResponse(
            {
                "vaultName": idx["vaultName"],
                "vaultPath": idx["vaultPath"],
                "folders": idx["folders"],
                "files": idx["files"],
                "counts": idx["counts"],
            }
        )
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_note_v2(request):
    relative_path = str(request.GET.get("path", "")).strip()
    try:
        svc = get_vault_service()
        if request.method == "GET":
            if not relative_path:
                return JsonResponse({"error": "path is required."}, status=400)
            return JsonResponse(svc.read_note(relative_path))
        if request.method not in {"POST", "PUT", "DELETE"}:
            return JsonResponse({"error": "Use GET, POST, PUT or DELETE."}, status=405)
        payload = _json_body(request)
        if request.method == "DELETE":
            if not relative_path:
                return JsonResponse({"error": "path is required."}, status=400)
            from backend.observability.tracing import traced_endpoint

            with traced_endpoint(
                "vault",
                "vault.delete",
                component="vault_bridge",
                input_summary=relative_path,
                attributes={"path": relative_path},
            ) as vsp:
                # AUD-01 + OROS-TASK-LIFECYCLE-01: bind deletion approval to Task + args digest.
                guardian = Guardian()
                approval_id = str(payload.get("approval_id", "")).strip()
                action, resource = "delete vault note", relative_path
                is_real_guardian = Guardian is _REAL_VAULT_GUARDIAN and type(guardian) is _REAL_VAULT_GUARDIAN
                handler_name = "vault_operation"
                handler_args = {"op": "delete", "path": relative_path}
                if approval_id:
                    row = guardian.get(approval_id) if (is_real_guardian and hasattr(guardian, "get")) else None
                    expected_digest = (
                        canonical_args_digest(handler_name, handler_args, resource)[1]
                        if (is_real_guardian and row and row.get("args_sha256"))
                        else None
                    )
                    consumed = (
                        guardian.consume_approved(
                            approval_id,
                            action,
                            resource,
                            task_id=row.get("task_id") if row else None,
                            args_sha256=expected_digest,
                        )
                        if is_real_guardian
                        else guardian.consume_approved(approval_id, action, resource)
                    )
                    if consumed:
                        authorization = {
                            "id": approval_id,
                            "task_id": row.get("task_id") if row else None,
                            "status": "consumed",
                            "allowed": True,
                        }
                    elif guardian.classify(action, resource) == 0:
                        authorization = guardian.authorize(action, resource)
                    else:
                        authorization = {"id": approval_id, "status": "pending", "allowed": False}
                elif guardian.classify(action, resource) == 0:
                    authorization = guardian.authorize(action, resource)
                elif is_real_guardian:
                    from .runtime.background.task_approval_lifecycle import request_task_approval

                    authorization = request_task_approval(
                        action=action,
                        resource=resource,
                        handler_name=handler_name,
                        handler_args=handler_args,
                        origin="vault",
                        title=f"Excluir nota do Vault: {relative_path}",
                        guardian=guardian,
                    )
                else:
                    authorization = guardian.authorize(action, resource)
                if not authorization["allowed"]:
                    if isinstance(vsp, dict):
                        vsp["status"] = "awaiting_approval"
                    return JsonResponse(
                        {"ok": False, "requires_approval": True, "approval": authorization},
                        status=202,
                    )
                res = svc.trash_note(relative_path)
                if is_real_guardian and authorization.get("task_id"):
                    from .views import _complete_inline_task

                    _complete_inline_task(authorization.get("task_id"), source="vault_delete", outcome=res)
                if isinstance(vsp, dict):
                    vsp["attributes"].update({
                        "output_summary": f"trashed:{relative_path}",
                        "persisted": True,
                        "effect_verified": bool(res.get("ok", True)),
                    })
                return JsonResponse(res)
        relative_path = str(payload.get("path", relative_path)).strip()
        if not relative_path:
            return JsonResponse({"error": "path is required."}, status=400)
        content = str(payload.get("content", ""))
        mode = str(payload.get("mode", "write"))
        create_only = request.method == "POST" and ("overwrite" in payload) and not bool(payload.get("overwrite"))
        from backend.observability.tracing import traced_endpoint

        with traced_endpoint(
            "vault",
            "vault.write",
            component="vault_bridge",
            input_summary=relative_path,
            attributes={"path": relative_path, "mode": mode, "create_only": create_only},
        ) as vsp:
            res = svc.write_note(relative_path, content, create_only=create_only, mode=mode)
            if isinstance(vsp, dict):
                vsp["attributes"].update({
                    "output_summary": f"wrote:{relative_path}",
                    "persisted": True,
                    "effect_verified": bool(res.get("ok", True)),
                })
            status_code = 201 if request.method == "POST" else 200
            return JsonResponse(res, status=status_code)
    except Exception as exc:
        return _error_response(exc)


def vault_asset(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        asset_path = get_vault_service().resolve_asset_path(str(request.GET.get("path", "")))
        ctype, _ = mimetypes.guess_type(str(asset_path))
        resp = FileResponse(open(asset_path, "rb"), content_type=ctype or "application/octet-stream")
        resp["Cache-Control"] = "public, max-age=120"
        return resp
    except Exception as exc:
        return _error_response(exc)


def vault_templates(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse({"templates": get_vault_service().list_templates()})
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_from_template(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        body = _json_body(request)
        res = get_vault_service().create_from_template(
            str(body.get("templatePath") or ""),
            str(body.get("title") or "Nova Nota"),
            folder=body.get("folder"),
            custom_vars=body.get("vars") or {},
        )
        return JsonResponse(res, status=201)
    except Exception as exc:
        return _error_response(exc)


def vault_books(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse(get_vault_service().list_books())
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_books_status(request):
    if request.method != "PATCH":
        return JsonResponse({"error": "Use PATCH."}, status=405)
    try:
        body = _json_body(request)
        return JsonResponse(get_vault_service().update_book_status(str(body.get("path") or ""), body))
    except Exception as exc:
        return _error_response(exc)


def vault_books_search(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        items = get_vault_service().search_books_online(str(request.GET.get("q", "")))
        return JsonResponse({"items": items})
    except Exception as exc:
        return _error_response(exc)


def vault_bases(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse({"bases": get_vault_service().list_bases()})
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_canvas(request):
    try:
        svc = get_vault_service()
        if request.method == "GET":
            return JsonResponse(svc.get_canvas(request.GET.get("path") or None))
        if request.method == "PUT":
            body = _json_body(request)
            return JsonResponse(
                svc.save_canvas(
                    str(body.get("path") or ""),
                    list(body.get("nodes") or []),
                    list(body.get("edges") or []),
                )
            )
        return JsonResponse({"error": "Use GET or PUT."}, status=405)
    except Exception as exc:
        return _error_response(exc)


def vault_git_status(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse(get_vault_service().git_status())
    except Exception as exc:
        return _error_response(exc)


def vault_git_log(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        limit = max(1, min(100, int(request.GET.get("limit", "30"))))
        return JsonResponse({"commits": get_vault_service().git_log(limit)})
    except Exception as exc:
        return _error_response(exc)


def vault_git_diff(request):
    if request.method != "GET":
        return JsonResponse({"error": "Use GET."}, status=405)
    try:
        return JsonResponse(
            get_vault_service().git_diff(
                path=request.GET.get("path") or None,
                commit=request.GET.get("commit") or None,
            )
        )
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_git_commit(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        body = _json_body(request)
        res = get_vault_service().git_commit(
            message=body.get("message"),
            push=bool(body.get("push", False)),
            source="manual",
        )
        return JsonResponse(res, status=200 if res.get("ok") else 400)
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_git_sync(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        body = _json_body(request)
        res = get_vault_service().git_sync(str(body.get("action") or "sync"))
        return JsonResponse(res, status=200 if res.get("ok") else 400)
    except Exception as exc:
        return _error_response(exc)


@csrf_exempt
def vault_git_config(request):
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)
    try:
        body = _json_body(request)
        return JsonResponse(get_vault_service().update_git_config(body))
    except Exception as exc:
        return _error_response(exc)

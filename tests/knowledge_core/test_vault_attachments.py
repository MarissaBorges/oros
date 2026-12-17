"""Vault asset identity, references and path boundary contracts."""

from __future__ import annotations

import os
from uuid import UUID

import pytest

from backend.knowledge_core import KnowledgeCore, VaultIndex
from backend.knowledge_core.vault_attachments import VaultAttachments, attachment_refs, resolve_ref


@pytest.fixture(scope="module")
def core():
    dsn = os.getenv("OROS_TEST_PG_DSN", "")
    if "dbname=oros_oke_f1" not in dsn:
        pytest.skip("isolated OKE PostgreSQL required")
    service = KnowledgeCore(dsn)
    service.migrate()
    return service


def test_attachment_scan_references_rename_and_missing(core, tmp_path):
    root = tmp_path / "vault"
    root.mkdir()
    (root / "images").mkdir()
    image = root / "images" / "figure.png"
    image.write_bytes(b"png fixture")
    note = root / "note.md"
    note.write_text("![[images/figure.png]] and ![figure](images/missing.pdf)", encoding="utf-8")
    index = VaultIndex(core)
    vault = index.register(root)
    assert index.scan(vault["id"])["created"] == 2
    files = {item["relative_path"]: item for item in index.list_files(vault["id"])}
    asset_id = files["images/figure.png"]["entity_id"]
    assert core.get_entity(asset_id)["entity_type"] == "vault_attachment"
    refs = VaultAttachments(core.dsn).list_refs(files["note.md"]["entity_id"])
    assert {row["raw_ref"]: row["status"] for row in refs} == {
        "images/figure.png": "resolved", "images/missing.pdf": "missing"}
    assert next(row for row in refs if row["raw_ref"] == "images/figure.png")["target_entity_id"] == asset_id

    renamed = root / "images" / "renamed.png"
    image.rename(renamed)
    result = index.scan_paths(vault["id"], {"images/figure.png", "images/renamed.png"})
    assert result["renamed"] == 1
    files = {item["relative_path"]: item for item in index.list_files(vault["id"])}
    assert files["images/renamed.png"]["entity_id"] == asset_id
    refs = VaultAttachments(core.dsn).list_refs(files["note.md"]["entity_id"])
    assert next(row for row in refs if row["raw_ref"] == "images/figure.png")["status"] == "missing"
    note.write_text("![[images/renamed.png]]", encoding="utf-8")
    index.scan_paths(vault["id"], {"note.md"})
    refs = VaultAttachments(core.dsn).list_refs(files["note.md"]["entity_id"])
    assert refs[0]["target_entity_id"] == asset_id
    renamed.unlink()
    assert index.scan_paths(vault["id"], {"images/renamed.png"})["missing"] == 1
    assert VaultAttachments(core.dsn).list_refs(files["note.md"]["entity_id"])[0]["status"] == "missing"


def test_invalid_external_paths_are_not_resolved(tmp_path):
    assets = {"images/inside.png": str(UUID(int=1))}
    assert resolve_ref("note.md", "../../outside.png", assets)[0] == "invalid"
    assert resolve_ref("note.md", "file:///etc/passwd.pdf", assets)[0] == "invalid"
    assert resolve_ref("note.md", "/tmp/outside.pdf", assets)[0] == "invalid"
    assert attachment_refs("![[images/inside.png]] ![[../../outside.png]]") == {
        "images/inside.png", "../../outside.png"}

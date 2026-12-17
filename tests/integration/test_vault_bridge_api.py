import json
import os
from pathlib import Path

import django
import pytest
from django.test import Client

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "backend.settings")
django.setup()


@pytest.fixture()
def temp_vault(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    vault = tmp_path / "vault"
    (vault / "Templates").mkdir(parents=True)
    (vault / "00 Entrada").mkdir(parents=True)
    (vault / "03 Estudos" / "Livros").mkdir(parents=True)
    (vault / ".obsidian").mkdir(parents=True)

    (vault / "00 Entrada" / "Boas Vindas.md").write_text(
        "---\ntitulo: Boas Vindas\ntags:\n  - oros\nstatus: ativo\n---\n\n# Boas Vindas\nVeja [[Projeto Alfa]].\n",
        encoding="utf-8",
    )
    (vault / "00 Entrada" / "Projeto Alfa.md").write_text(
        "# Projeto Alfa\n#oros\n",
        encoding="utf-8",
    )
    (vault / "Templates" / "tpl nota.md").write_text(
        "---\ntitulo: \"{{title}}\"\ndata: \"{{date}}\"\n---\n\n# {{title}}\n",
        encoding="utf-8",
    )
    (vault / "03 Estudos" / "Livros" / "Clean Code.md").write_text(
        "---\ntitulo: Clean Code\nautor: Robert C. Martin\ntags:\n  - livros\nstatus: lendo\n---\n",
        encoding="utf-8",
    )
    (vault / "Estudos.base").write_text(
        "filters:\n  and:\n    - file.hasTag(\"livros\")\norder:\n  - titulo\n  - status\n",
        encoding="utf-8",
    )
    (vault / "Mapa.canvas").write_text(
        json.dumps({"nodes": [{"id": "n1", "type": "text", "text": "Core", "x": 0, "y": 0, "width": 200, "height": 80}], "edges": []}),
        encoding="utf-8",
    )
    (vault / "logo.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'></svg>", encoding="utf-8")

    monkeypatch.setenv("OROS_VAULT_PATH", str(vault))
    return vault


def test_vault_bridge_info_and_tree(temp_vault: Path) -> None:
    client = Client()
    info = client.get("/api/vault/info")
    assert info.status_code == 200
    info_json = info.json()
    assert info_json["connected"] is True
    assert info_json["counts"]["md"] >= 4
    assert info_json["counts"]["canvas"] == 1
    assert info_json["counts"]["base"] == 1

    tree = client.get("/api/vault/tree?refresh=1")
    assert tree.status_code == 200
    tree_json = tree.json()
    assert any(f["path"] == "00 Entrada/Boas Vindas.md" for f in tree_json["files"])


def test_vault_bridge_note_crud_and_conflict(temp_vault: Path) -> None:
    client = Client()

    created = client.post(
        "/api/vault/note",
        data=json.dumps({"path": "00 Entrada/Nova Nota.md", "content": "# Olá\nTexto inicial", "overwrite": False}),
        content_type="application/json",
    )
    assert created.status_code == 201
    assert created.json()["ok"] is True

    conflict = client.post(
        "/api/vault/note",
        data=json.dumps({"path": "00 Entrada/Nova Nota.md", "content": "x", "overwrite": False}),
        content_type="application/json",
    )
    assert conflict.status_code == 409

    fetched = client.get("/api/vault/note?path=00%20Entrada/Nova%20Nota.md")
    assert fetched.status_code == 200
    assert "Texto inicial" in fetched.json()["content"]

    updated = client.put(
        "/api/vault/note",
        data=json.dumps({"path": "00 Entrada/Nova Nota.md", "content": "# Olá\nTexto atualizado"}),
        content_type="application/json",
    )
    assert updated.status_code == 200
    assert "Texto atualizado" in (temp_vault / "00 Entrada" / "Nova Nota.md").read_text(encoding="utf-8")

    # Unapproved delete triggers Guardian 202 (AUD-01: ?approved=1 is now
    # ignored); approving the pending record and retrying consumes it once.
    unapproved = client.delete("/api/vault/note?path=00%20Entrada/Nova%20Nota.md")
    assert unapproved.status_code == 202
    assert unapproved.json()["requires_approval"] is True
    pending_id = unapproved.json()["approval"]["id"]

    still_blocked = client.delete("/api/vault/note?path=00%20Entrada/Nova%20Nota.md&approved=1")
    assert still_blocked.status_code == 202
    assert (temp_vault / "00 Entrada" / "Nova Nota.md").exists()

    approved = client.post(f"/api/guardian/{pending_id}/approve", data="{}", content_type="application/json")
    assert approved.status_code == 200

    trashed = client.delete(
        "/api/vault/note?path=00%20Entrada/Nova%20Nota.md",
        data=json.dumps({"approval_id": pending_id}),
        content_type="application/json",
    )
    assert trashed.status_code == 200, trashed.content
    assert trashed.json()["ok"] is True
    assert not (temp_vault / "00 Entrada" / "Nova Nota.md").exists()
    assert any((temp_vault / ".trash").iterdir())


def test_vault_bridge_templates_books_bases_canvas_and_assets(temp_vault: Path) -> None:
    client = Client()

    tpls = client.get("/api/vault/templates")
    assert tpls.status_code == 200
    assert any(t["path"] == "Templates/tpl nota.md" for t in tpls.json()["templates"])

    from_tpl = client.post(
        "/api/vault/from-template",
        data=json.dumps({"templatePath": "Templates/tpl nota.md", "title": "Nota Gerada"}),
        content_type="application/json",
    )
    assert from_tpl.status_code == 201
    assert from_tpl.json()["path"] == "00 Entrada/Nota Gerada.md"

    books = client.get("/api/vault/books")
    assert books.status_code == 200
    assert books.json()["books"][0]["title"] == "Clean Code"

    patched = client.patch(
        "/api/vault/books/status",
        data=json.dumps({"path": "03 Estudos/Livros/Clean Code.md", "status": "lido"}),
        content_type="application/json",
    )
    assert patched.status_code == 200
    assert "status: lido" in (temp_vault / "03 Estudos" / "Livros" / "Clean Code.md").read_text(encoding="utf-8")

    bases = client.get("/api/vault/bases")
    assert bases.status_code == 200
    assert len(bases.json()["bases"][0]["rows"]) == 1

    canvas = client.get("/api/vault/canvas")
    assert canvas.status_code == 200
    assert canvas.json()["current"]["name"] == "Mapa"

    saved_canvas = client.put(
        "/api/vault/canvas",
        data=json.dumps({"path": "Mapa.canvas", "nodes": [{"id": "n2", "type": "text", "text": "Novo", "x": 10, "y": 10, "width": 100, "height": 60}], "edges": []}),
        content_type="application/json",
    )
    assert saved_canvas.status_code == 200

    asset = client.get("/api/vault/asset?path=logo.svg")
    assert asset.status_code == 200


def test_vault_bridge_blocks_path_traversal_and_system_dirs(temp_vault: Path) -> None:
    client = Client()
    for bad_path in ("../etc/passwd", ".obsidian/app.json", ".git/config"):
        res = client.get(f"/api/vault/note?path={bad_path}")
        assert res.status_code in (400, 403)
        post_res = client.post(
            "/api/vault/note",
            data=json.dumps({"path": bad_path, "content": "hack"}),
            content_type="application/json",
        )
        assert post_res.status_code in (400, 403)

#!/usr/bin/env python3
"""CLI wrapper to import local Receita Federal Open Data CNPJ files into LocalCNPJIndex.

Zero automatic downloads. Example:
  .venv/bin/python scripts/import_receita_cnpj.py \
    --municipios Municipios.zip \
    --empresas Empresas0.zip \
    --estabelecimentos Estabelecimentos0.zip \
    --uf GO --municipality Catalao --competencia 2026-12 \
    --output data/spector-cnpj-local.sqlite3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.spector.providers.receita_importer import import_receita_open_data  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Import local Receita Federal Open Data CNPJ CSV/ZIP files.")
    parser.add_argument("--municipios", required=True, type=Path, help="Official RFB Municipios CSV/ZIP path")
    parser.add_argument("--empresas", required=True, action="append", type=Path, help="RFB Empresas CSV/ZIP path (repeatable)")
    parser.add_argument("--estabelecimentos", required=True, action="append", type=Path, help="RFB Estabelecimentos CSV/ZIP path (repeatable)")
    parser.add_argument("--uf", default="", help="Optional UF filter (e.g. GO)")
    parser.add_argument("--municipality", default="", help="Optional municipality name filter (e.g. Catalão)")
    parser.add_argument("--competencia", default="", help="Dataset competence tag (e.g. 2026-12)")
    parser.add_argument("--active-only", action="store_true", help="Import only ATIVA (02) establishments")
    parser.add_argument("--output", default=Path("data/spector-cnpj-local.sqlite3"), type=Path)
    args = parser.parse_args()

    result = import_receita_open_data(
        municipios_path=args.municipios,
        estabelecimentos_paths=args.estabelecimentos,
        empresas_paths=args.empresas,
        output_db_path=args.output,
        uf=args.uf or None,
        municipality=args.municipality or None,
        competencia=args.competencia,
        active_only=args.active_only,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

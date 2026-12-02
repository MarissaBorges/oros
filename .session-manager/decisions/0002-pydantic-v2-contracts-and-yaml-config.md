# ADR-0002: Strict Pydantic v2 schemas and layered YAML settings

- Status: accepted
- Date: 2026-11-27
- Deciders: User, Session Manager
- Related tasks: OROS-F11

## Context
`etapa_1_oros.md` §3.1 and §3.2 mandate typed communication contracts validated via Pydantic and behavior configuration decoupled from code using YAML categories (`system`, `routing`, `autonomy`, `communication`, `execution`, `evolution`, etc.), while `config/oros.json` already holds local allowlists and vault settings.

## Decision
Adopt Pydantic v2 models (`extra="forbid"`, assignment validation) for typed domain payloads and layered YAML+JSON schema resolution via PyYAML and environment overrides.

## Alternatives considered
- Standard-library `dataclasses` with manual checks:
  - Pros: Zero extra package install.
  - Cons: Violates explicit Pydantic specification in §3.1 and duplicates serialization/validation boilerplate.

## Consequences
- Positive: Uniform rejection of unknown fields (`FND-04`), safe atomic config reloads preserving last valid state (`FND-02`), and clean JSON/dict interoperability.
- Negative: Adds `pydantic>=2.7` and `pyyaml>=6.0` as explicit runtime dependencies in `pyproject.toml`.
- Follow-up: Validate all contracts and config precedence layers in `tests/unit/test_fnd_contracts.py` and `tests/unit/test_fnd_config.py`.

## Evidence and references
- [pyproject.toml](pyproject.toml)
- [etapa_1_oros.md](etapa_1_oros.md)

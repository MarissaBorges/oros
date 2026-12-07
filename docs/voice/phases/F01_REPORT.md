# Relatório da Fase F01 — Contratos e Arquitetura de Voz em Tempo Real

## Resultado
- **Concluída** (contratos Pydantic v2, configuração validada de perfis Local/Híbrido, protocolos agnósticos de modelo, filas limitadas, tokens de cancelamento, dispatcher de eventos e testes unitários/concorrência).

## Inspeção
- Arquivos revisados para alinhamento de contratos: [backend/contracts/__init__.py](../../../backend/contracts/__init__.py), [backend/contracts/common.py](../../../backend/contracts/common.py), [backend/contracts/events.py](../../../backend/contracts/events.py), [backend/config/schema.py](../../../backend/config/schema.py), [backend/config/defaults/default.yaml](../../../backend/config/defaults/default.yaml).

## Implementação
- **Arquivos criados:**
  - [backend/contracts/voice.py](../../../backend/contracts/voice.py)
  - [backend/speech/realtime/__init__.py](../../../backend/speech/realtime/__init__.py)
  - [backend/speech/realtime/protocols.py](../../../backend/speech/realtime/protocols.py)
  - [backend/speech/realtime/bus.py](../../../backend/speech/realtime/bus.py)
  - [backend/speech/realtime/profile_manager.py](../../../backend/speech/realtime/profile_manager.py)
  - [tests/speech/test_voice_contracts_f01.py](../../../tests/speech/test_voice_contracts_f01.py)
  - [.session-manager/decisions/0005-realtime-voice-runtime-architecture.md](../../../.session-manager/decisions/0005-realtime-voice-runtime-architecture.md)
  - [docs/voice/CONTRACTS.md](../CONTRACTS.md)
  - [docs/voice/PROFILES_CONFIG.md](../PROFILES_CONFIG.md)
  - [docs/voice/phases/F01_REPORT.md](F01_REPORT.md)
- **Arquivos alterados:**
  - [backend/contracts/events.py](../../../backend/contracts/events.py) (`StandardEventType.VOICE_*`)
  - [backend/contracts/__init__.py](../../../backend/contracts/__init__.py)
  - [backend/config/schema.py](../../../backend/config/schema.py) (`VoiceConfig` e sub-modelos em `OrosConfig`)
  - [backend/config/defaults/default.yaml](../../../backend/config/defaults/default.yaml) (`voice:` padrão)
  - [.session-manager/TASKS.md](../../../.session-manager/TASKS.md)
- **Alterações em contratos:** Somente adições retrocompatíveis (`VoiceConfig` com `default_factory`, novos enums/modelos em `backend/contracts/voice.py`, novos membros em `StandardEventType`).

## Testes
- **Focado F01:** `.venv/bin/pytest -v tests/speech/test_voice_contracts_f01.py` → **`5 passed in 0.28s`** (0 falhas).
- **Regressão offline completa:** `.venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint` → **`305 passed, 1 deselected`** (exit code `0`).
- **Django check:** `.venv/bin/python backend/manage.py check` → `System check identified no issues (0 silenced).`
- **Higiene:** `git diff --check` limpo.

## Desempenho
- Sem dependência de modelos externos ou GPU nesta fase; testes validam backpressure (`drop_oldest`/`drop_newest`) e estresse concorrente com 4 threads e 400 itens sem bloqueio.

## Pendências
- Os protocolos criados agora serão implementados e medidos contra os modelos reais na Fase F02 e seguintes.

## Próxima fase
- Todos os critérios de conclusão da Fase F01 atendidos.
- Avançar para **Fase F02 — Benchmark e seleção dos modelos**.

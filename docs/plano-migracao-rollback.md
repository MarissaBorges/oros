# Plano de Migração e Rollback

## Estratégia
- Implantação gradual: Shadow → Assisted → Automatic → Resilient → Production.
- Rollback possível em cada estágio (não houve corte sobre o caminho anterior).
- Migrações de banco incrementais (`v019_credentials.py`, `v020_intelligence_providers.py`, ...).

## Rollback de código e configuração
- Reaproveitar `backend/evolution/rollback_manager.py` (restaura baselines de prompt/config/arquivo com evidência).
- Reaproveitar `patch_generator.py` e `change_planner.py` (staging/ativação controlada).
- SQLite: migrações são idempotentes; reversão exige script de downgrade ou restauração de backup do `data/`.

## Critério de parada
- Nenhuma implementação estrutural começa antes do mapa de integração (Lote 0) ser validado.
- Rollback acionado se qualquer estágio quebrar funcionalidade existente (voz, chat local, consumo).

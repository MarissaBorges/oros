# Estratégia de testes

| Fase | Gates mínimos |
| --- | --- |
| F1 | Migração vazia e sobre cópia, idempotência, FKs, tombstone, reversão, backup/restauração, contratos de identidade/relação |
| F2 | Vault somente leitura, edição externa, conflito, interrupção/retomada, formatos de documento, OCR, página e duplicata |
| F3 | STD-001–010, progresso compartilhado, ordem independente, plano sem trilha, domínio separado, operação sem IA |
| F4 | Relações transversais, fonte reutilizada, projeto multi módulo, origem excluída, rastreabilidade |
| F5 | Recuperação lexical/semântica, filtro de escopo, reindexação, citações, ausência honesta, falha de modelo |
| F6 | Navegação real, teclado, telas pequenas, grafo abrindo original, Study independente |
| F7 | Regressão, offline, reinício, memória/CPU, tamanho de índices, backup/restauração e evidência de aceite |

Baseline F0: 53 e 115 testes Python em suítes focadas, 3 Node e `manage.py check` aprovados. O conjunto completo de testes não tem baseline aprovado; isso deve ser obtido antes do corte de dados. Cada gate registra comando, ambiente, resultado e limitações em `TASKS.md`.

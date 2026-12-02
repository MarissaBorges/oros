# Fase 1.3 — benchmark local inicial

Data: 2026-12-01. Comando: `PYTHONPATH=. .venv/bin/python tests/benchmarks/test_local_models.py`.
Backend: Ollama local. Cada modelo recebeu uma execução de cada um dos seis casos
(raciocínio aritmético, instrução exata, decomposição, JSON estruturado, chamada
de ferramenta e retenção de contexto em três turnos).

| Modelo | Casos | Latência média | P95 observado | RAM máxima observada | VRAM máxima observada |
|---|---:|---:|---:|---:|---:|
| qwen2.5:3b | 6/6 | 1911 ms | 2794 ms | 68,42% | 2712 MB |
| qwen3:4b-instruct | 6/6 | 2357 ms | 3402 ms | 68,66% | 2665 MB |

Os valores de RAM e VRAM são leituras após cada requisição, não picos contínuos
atribuíveis isoladamente ao processo. O P95 é uma estatística descritiva de apenas
seis observações por modelo. Os casos são smoke tests; não estabelecem qualidade
geral, confiabilidade em sessões longas ou superioridade entre modelos. A
configuração padrão existente (`qwen2.5:3b` para general/knowledge e
`qwen3:4b-instruct` para deep_reasoning) foi mantida. Uma seleção definitiva
exige avaliação maior antes de alterar os padrões.

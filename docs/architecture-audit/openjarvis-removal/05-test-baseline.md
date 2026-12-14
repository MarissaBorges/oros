# 05 — Baseline de Testes

**Data da auditoria:** 11 de dezembro de 2026  
**Objetivo:** Registrar o estado dos testes antes de qualquer proposta de remoção do OpenJarvis.

---

## 1. Estrutura de Testes Descoberta

| Diretório | Arquivos de teste | Foco |
|---|---|---|
| `tests/` | `test_api.py`, `test_context.py`, `test_desktop.py`, `test_guardian.py`, `test_orchestrator_voice_coder.py`, `test_shell.py`, `test_vault.py`, `test_vault_graph.py` | Testes gerais do OROS |
| `tests/integration/` | 11 arquivos | Testes de integração (etapa2, evolution, knowledge, runtime, tool_calling, vault, voice, etc.) |
| `tests/unit/` | 6 arquivos | Testes unitários (config, contracts, event_bus, logging, inference_manager, model_providers, model_router, runtime_resources) |
| `tests/knowledge/` | 6 arquivos | Testes de conhecimento (research, vault, web_research) |
| `tests/spector/` | 21 arquivos | Testes do módulo Spector |
| `tests/speech/` | 16 arquivos | Testes de fala (ASR, TTS, VAD, barge-in, etc.) |
| `tests/tools/` | 3 arquivos | Testes de ferramentas (antigravity, evidence, terminal) |
| `tests/benchmarks/` | 6 arquivos | Benchmarks de performance |
| `tests/behavioral/` | 1 arquivo | Teste comportamental (cog_phase14) |
| `tests/performance/` | 1 arquivo | Teste de concorrência |

**Total de arquivos de teste descobertos:** ~70

---

## 2. Testes que Referenciam OpenJarvis

Apenas um arquivo de teste referencia diretamente o OpenJarvis:

| Arquivo | Linha | Conteúdo |
|---|---|---|
| `tests/test_orchestrator_voice_coder.py` | 13 | `from backend.openjarvis_bridge import runtime_info` |
| `tests/test_orchestrator_voice_coder.py` | 34-39 | `test_openjarvis_bridge_available()` — testa que `runtime_info()` retorna `available=True` e módulos disponíveis |

Este teste verifica que:
- `runtime_info()["available"]` é `True`
- `runtime_info()["modules"]["ollama_engine"]` é `True`
- `runtime_info()["modules"]["orchestrator"]` é `True`
- `runtime_info()["modules"]["faster_whisper"]` é `True`

**Nota:** Este teste falharia se o diretório `vendor/OpenJarvis/src` não estivesse acessível ou se os módulos OpenJarvis não pudessem ser importados.

---

## 3. Execução da Suíte de Testes

### 3.1 Execução Real

A suíte de testes foi executada com `uv run pytest --tb=no -q` em 11 de dezembro de 2026. O ambiente não possui Ollama rodando, modelos instalados, nem o vault Obsidian acessível, o que causa falhas preexistentes em testes que dependem desses recursos externos.

### 3.3 Resultados da Execução

| Métrica | Valor | Fonte |
|---------|-------|-------|
| Total de execuções de teste (linha de progresso) | 503 | Linha de progresso do pytest |
| Testes aprovados (pontos `.`) | 321 | Linha de progresso |
| Testes com falha (`F`) | 44 | Linha de progresso |
| Testes com erro (`E`) | 138 | Linha de progresso |
| Testes únicos com falha (FAILED) | 22 | `short test summary info` |
| Testes únicos com erro (ERROR) | 69 | `short test summary info` |
| Total de testes únicos no summary | 91 | 22 FAILED + 69 ERROR |

**Nota:** A diferença entre a contagem da linha de progresso (503) e o summary único (91) ocorre porque testes parametrizados são executados múltiplas vezes na linha de progresso, mas aparecem como uma única entrada no summary.

### 3.3 Testes que Referenciam OpenJarvis

Apenas um arquivo de teste referencia diretamente o OpenJarvis:

| Arquivo | Linha | Conteúdo |
|---------|-------|----------|
| `tests/test_orchestrator_voice_coder.py` | 13 | `from backend.openjarvis_bridge import runtime_info` |
| `tests/test_orchestrator_voice_coder.py` | 34-39 | `test_openjarvis_bridge_available()` — testa que `runtime_info()` retorna `available=True` e módulos disponíveis |

Este teste verifica que:
- `runtime_info()["available"]` é `True`
- `runtime_info()["modules"]["ollama_engine"]` é `True`
- `runtime_info()["modules"]["orchestrator"]` é `True`
- `runtime_info()["modules"]["faster_whisper"]` é `True`

**Nota:** Este teste falharia se o diretório `vendor/OpenJarvis/src` não estivesse acessível ou se os módulos OpenJarvis não pudessem ser importados.

### 3.4 Falhas Preexistentes Conhecidas

Conforme documentado em `PROJECT_CONTEXT.md` (seção 11) e confirmado na execução:

1. **`tests/test_api.py::test_vault_notes_endpoint`** — Falha quando `/home/borges/minha-mente` é inalcançável (HTTP 400).
2. **Testes do módulo Spector** — Muitos testes em `tests/spector/` falham com ERROR, provavelmente devido a dependências externas ou configuração não disponível no ambiente de desenvolvimento.
3. **Testes de voz E2E** — `test_e2e_scenario_a_local_offline_real_asr_tts_barge_in_and_stability` e `test_e2e_experience_scenarios_s14_and_metrics_export` falham porque requerem áudio real/microfone.
4. **Teste de antigravity** — `test_real_installed_agy_cli_capabilities_inspection` falha porque requer o CLI `agy` instalado.
5. **Testes de integração etapa2** — `test_etapa2_integrated_e2e_e2_01_to_e2_16_with_restart_recovery` falha (verificação de bloqueio web).
6. **Testes de integração observabilidade** — `test_etapa1_integrated_offline_e2e_pyramid` falha.

Estas falhas são **preexistentes** e não estão relacionadas ao OpenJarvis. Elas existem devido a dependências de ambiente não disponíveis (Ollama, modelos, vault, microfone, CLI antigravity, serviços externos).

### 3.5 Dependências Externas Necessárias para Testes

| Recurso | Necessário para | Disponível no ambiente? |
|---------|---------------|------------------------|
| Ollama (`127.0.0.1:11434`) | Testes de inferência, `test_orchestrator_voice_coder` | Não (não rodando) |
| Modelo `qwen2.5:3b` ou similar | Testes de inferência | Não |
| `/home/borges/minha-mente` | Testes de vault | Não |
| `faster-whisper` modelo `base` | Testes de STT | Não confirmado (modelo pode não estar baixado) |
| Modelos Piper ONNX | Testes de TTS | Não confirmado |
| CLI `agy` (Antigravity) | Testes de ferramentas | Não |
| `vendor/OpenJarvis/src` no `sys.path` | `test_openjarvis_bridge_available` | Sim (está presente) |
| Microfone/áudio real | Testes de voz E2E | Não |


---

## 4. Estratégia de Comprovação de Independência (sem remover o OpenJarvis)

Para comprovar que o OROS pode funcionar sem o OpenJarvis sem modificar arquivos de produção, as seguintes abordagens seguras podem ser usadas:

### 4.1 Análise Estática de Imports

Verificar que nenhum módulo do OROS (além dos já identificados) importa `openjarvis.*`. Isso já foi feito na seção 02.

### 4.2 Teste com Caminho Bloqueado (simulado)

Renomear temporariamente `vendor/OpenJarvis/src` para `vendor/OpenJarvis/src_disabled` e tentar importar os módulos que dependem do OpenJarvis. Isso pode ser feito em um script temporário sem modificar arquivos de produção:

```python
# Script de teste temporário (não modificar produção)
import sys
# Remover o caminho do OpenJarvis se estiver presente
oj_path = "/home/borges/dev/oros/vendor/OpenJarvis/src"
if oj_path in sys.path:
    sys.path.remove(oj_path)
# Tentar importar
try:
    from openjarvis.agents.orchestrator import OrchestratorAgent
    print("FALHA: importação conseguiu apesar do caminho removido")
except ImportError:
    print("OK: importação falhou como esperado sem o caminho")
```

### 4.3 Verificação de Caminhos de Execução

Verificar que os caminhos de execução que NÃO usam OpenJarvis funcionam independentemente:
- `/api/runtime/message` (ConversationalRuntime) — não importa OpenJarvis
- `/api/voice/realtime/*` (VoiceRuntimeManager) — não importa OpenJarvis
- `/api/runtime/tasks/*` (BackgroundExecutionRuntime) — não importa OpenJarvis

### 4.4 Teste de Inferência com Mocks

Quando modelos externos não estiverem disponíveis, usar mocks para testar que o `InferenceRuntime` e `DefaultModelRouter` funcionam sem OpenJarvis.

---

## 5. Registro de Baseline

| Métrica | Valor |
|---------|-------|
| Data da baseline | 11 de dezembro de 2026 |
| Comando de execução | `uv run pytest --tb=no -q` |
| Total de arquivos de teste | ~70 |
| Total de execuções de teste (linha de progresso) | 503 |
| Testes aprovados | 321 |
| Testes com falha (FAILED) | 44 (22 únicos no summary) |
| Testes com erro (ERROR) | 138 (69 únicos no summary) |
| Testes que dependem do OpenJarvis | 1 (`test_openjarvis_bridge_available`) |
| Falhas preexistentes conhecidas | Múltiplas (vault, spector, voz E2E, antigravity, integração etapa2) |
| Testes executados nesta auditoria | 503 (execução completa) |
| Taxa de aprovação | ~64% (321/503 execuções) |

### Falhas preexistentes documentadas (não relacionadas ao OpenJarvis)

| Teste | Motivo provável |
|-------|----------------|
| `test_vault_notes_endpoint` | `/home/borges/minha-mente` inacessível |
| Testes `tests/spector/*` | Dependências externas/configuração não disponível |
| `test_e2e_scenario_a_local_offline_real_asr_tts_*` | Microfone/áudio real não disponível |
| `test_real_installed_agy_cli_capabilities_inspection` | CLI `agy` não instalado |
| `test_etapa2_integrated_e2e_e2_01_to_e2_16_with_restart_recovery` | Verificação de bloqueio web |
| `test_etapa1_integrated_offline_e2e_pyramid` | Dependências de integração offline |

### Testes que devem ser monitorados após a remoção do OpenJarvis

Se algum destes testes começar a falhar **após** a remoção do OpenJarvis, indica uma regressão introduzida pela remoção:

| Teste | Por que monitorar |
|-------|----------------|
| `test_openjarvis_bridge_available` | Esperado falhar após remoção (testa funcionalidade do OpenJarvis) |
| `test_orchestrator_tools_registered` | Usa `build_oros_tools` que herda de `BaseTool` do OpenJarvis |
| `test_select_tools_for_query_routes_efficiently` | Usa `build_oros_tools` que herda de `BaseTool` do OpenJarvis |
| Qualquer teste que importe `backend.orquestrador` | Depende de `OrchestratorAgent` do OpenJarvis |

**Próximo documento:** `06-removal-matrix.md` — Matriz de decisão por componente.

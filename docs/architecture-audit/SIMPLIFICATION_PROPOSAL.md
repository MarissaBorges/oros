# Proposta de Simplificação Arquitetural — O.R.O.S.

**Data da proposta:** 11 de dezembro de 2026  
**Status:** Recomendação apenas. Nenhuma mudança foi implementada.  
**Base:** Todos os problemas identificados possuem referências a arquivos, classes e funções reais do repositório.

---

## Princípios Arquiteturais da Proposta

1. **Cada módulo tem uma razão clara para existir.** Não manter componentes duplicados ou paralelos sem justificativa.
2. **Cada responsabilidade tem um lugar definido.** Uma funcionalidade = um único ponto de implementação.
3. **Preservar o que funciona.** Não reescrever componentes estáveis apenas para reduzir a quantidade de arquivos.
4. **Evolução incremental.** As mudanças podem ser implementadas uma de cada vez, sem quebrar o sistema em produção.
5. **Domínios separados.** O assistente pessoal (OROS) e o módulo comercial (spector) devem ter fronteiras claras.

---

## O Que Permanece (Intocável Inicialmente)

Estes componentes são essenciais e funcionam consistentemente. Qualquer simplificação deve preservá-los.

| Componente | Arquivo(s) | Por que permanece |
|------------|------------|-------------------|
| Fluxo de conversação texto | `backend/orchestrator.py` (`run_orchestrator`), `backend/views.py` (`chat`, `chat_stream`) | Interface principal do usuário |
| Seleção de modelo Ollama | `backend/rag.py` (`select_best_chat_model`) | Calibrado para 4GB VRAM, modelos 3B/4B |
| Pipeline STT/TTS | `backend/voice.py`, `backend/speech/pipeline/` | Funciona cross-browser |
| Inferência com ciclo de vida | `backend/infrastructure/models/inference_runtime.py`, `inference_manager.py` | Essencial para GPU 4GB |
| Persistência | `backend/infrastructure/persistence/` | WAL + FTS5, dados do usuário |
| Segurança / Guardian | `backend/security/execution_gateway.py`, `backend/guardian.py` | Controle de ações destrutivas |
| Execução de shell/código | `backend/tools/terminal/`, `backend/tools/antigravity/` | Automação principal do produto |
| EventBus | `backend/core/event_bus.py` | Comunicação interna |
| Configuração | `backend/config/config_manager.py`, `schema.py` | Pydantic v2, camadas YAML/JSON/env |
| Endpoints API | `backend/views.py`, `backend/urls.py` | Interface com frontend |

---

## O Que Pode Mudar (Consolidações e Simplificações)

### Mudança 1 — Unificar caminho de conversação (Prioridade 1)

**Problema:** Dois caminhos paralelos (`run_orchestrator` em `backend/orchestrator.py` e `ConversationManager.handle_message()` em `conversation_manager.py`) com dois bancos (`chat-history.sqlite3` e `oros.sqlite3`).

**Solução:** Criar um único `ChatOrchestrator` que seja o ponto único de entrada para mensagens de usuário, delegando para handlers específicos (texto, voz, tarefas background). Manter ambos os endpoints funcionando durante a transição, mas com um único banco de conversação por baixo.

**Arquivos envolvidos:**
- `backend/orchestrator.py` (`run_orchestrator`)
- `backend/runtime/conversation/conversation_manager.py` (`ConversationManager`)
- `backend/views.py` (`chat`, `chat_stream`, `runtime_message`)
- `backend/app/bootstrap.py` (montagem)
- `backend/infrastructure/persistence/` (bancos)

**Benefício esperado:** Um único estado de conversação; menos código para manter; frontend com um único endpoint lógico.

**Risco:** Alta — reescrever o caminho principal pode introduzir regressões. Mitigação: implementar em paralelo, manter `/api/chat` funcionando, migrar gradualmente.

**Incremental:** Sim. Pode começar unificando apenas a persistência (um banco), depois a lógica de processamento.

---

### Mudança 2 — Unificar sistema de voz (Prioridade 1)

**Problema:** Três camadas de voz (`backend/voice.py`, `backend/voice_manager/`, `backend/speech/realtime/`) com dois arquivos de configuração (`voice-settings.json` e `active_voice_config.json`).

**Solução:** Manter `voice_manager/` como único gerenciador de TTS (já tem snapshots, validação Pydantic, gravação atômica, monitoramento). Adaptar `backend/voice.py` para delegar síntese a `get_voice_manager()`. Unificar configuração em `active_voice_config.json`. O `speech/realtime/` permanece como pipeline full-duplex, mas consome o mesmo gerenciador de voz.

**Arquivos envolvidos:**
- `backend/voice.py` (`synthesize_speech_detailed`, `synthesize_speech_with_mime`)
- `backend/voice_manager/orchestrator.py` (`VoiceManager`)
- `backend/voice_manager/config.py` (`VoiceConfigurationManager`)
- `backend/speech/realtime/manager.py` (`VoiceRuntimeManager`)
- `data/voice-settings.json`, `data/active_voice_config.json`

**Benefício esperado:** Um único gerenciador de TTS; um único arquivo de configuração; menos duplicação de normalização de texto (`clean_for_speech` vs `LanguagePronunciationController`).

**Risco:** Média — `voice.py` é usado por endpoints críticos. Mitigação: manter `voice.py` como wrapper delegando ao `voice_manager` durante a transição.

**Incremental:** Sim. Começar unificando configuração, depois síntese.

---

### Mudança 3 — Consolidar roteador de modelo (Prioridade 2)

**Problema:** Dois roteadores (`DefaultModelRouter` em `core/model_router.py` e `ModelSelector` em `intelligence/orchestrator/selector.py`) sem evidência de que ambos afetem a decisão final.

**Solução:** Manter `DefaultModelRouter` como único ponto de decisão. Integrar a lógica de health/circuit/quota do `ModelSelector` diretamente no `DefaultModelRouter.is_provider_available()` ou no `InferenceRuntime`, ou remover `ModelSelector` se não for usado.

**Arquivos envolvidos:**
- `backend/core/model_router.py` (`DefaultModelRouter`)
- `backend/intelligence/orchestrator/selector.py` (`ModelSelector`)
- `backend/intelligence/orchestrator/circuit_breaker.py`
- `backend/intelligence/orchestrator/health.py`
- `backend/intelligence/orchestrator/quotas.py`
- `backend/app/bootstrap.py` (montagem)

**Benefício esperado:** Um único ponto de decisão de modelo; mais fácil de rastrear por que um modelo foi selecionado.

**Risco:** Média — alterar o router pode afetar seleção de modelo em produção. Mitigação: testes de seleção de modelo antes e depois.

**Incremental:** Sim. Pode integrar gradualmente a lógica de health/quota.

---

### Mudança 4 — Consolidar sistemas de ferramentas (Prioridade 2)

**Problema:** Duas APIs de ferramentas (`BaseTools` legado em `orchestrator.py` e `ToolRegistry` + `ExecutionGateway` em `cognition/tool_use.py` + `security/execution_gateway.py`).

**Solução:** Manter `ToolRegistry` + `ExecutionGateway` como registro único. Adaptar `build_oros_tools()` para registrar as ferramentas no `ToolRegistry` em vez de retornar lista de `BaseTools`. O caminho legacy pode continuar usando as mesmas definições de ferramenta, mas através do registro unificado.

**Arquivos envolvidos:**
- `backend/orchestrator.py` (`build_oros_tools`)
- `backend/cognition/tool_use.py` (`ToolRegistry`)
- `backend/security/execution_gateway.py` (`ExecutionGateway`)
- `backend/app/bootstrap.py` (registro de ferramentas)

**Benefício esperado:** Um único registro de ferramentas; um único gate de execução; mais fácil adicionar novas ferramentas.

**Risco:** Média — o caminho legacy depende diretamente das `BaseTools`. Mitigação: wrapper de compatibilidade durante transição.

**Incremental:** Sim. Registrar ferramentas uma por vez no `ToolRegistry`.

---

### Mudança 5 — Unificar bancos de conversação (Prioridade 2)

**Problema:** Dois bancos (`chat-history.sqlite3` e `oros.sqlite3`) armazenando conversas separadamente.

**Solução:** Escolher um banco único (recomendado: `oros.sqlite3`, que já tem esquema mais completo com 20 migrações) e migrar dados do `chat-history.sqlite3`. Atualizar `_persist_chat_turn()` e `_load_db_history()` em `views.py` para usar o banco unificado.

**Arquivos envolvidos:**
- `backend/views.py` (`_persist_chat_turn`, `_load_db_history`, `chat_history`, `conversation_detail`)
- `backend/infrastructure/persistence/repositories/conversations.py`
- `backend/app/bootstrap.py` (repositórios)

**Benefício esperado:** Estado de conversação unificado; um único esquema; frontend com fonte única de verdade.

**Risco:** Alta — migração de dados e mudança em endpoints críticos. Mitigação: manter ambos os bancos durante transição, escrever no novo, ler dos dois até completar migração.

**Incremental:** Sim. Dupla escrita durante período de transição.

---

### Mudança 6 — Avaliar módulo spector (Prioridade 3)

**Problema:** Módulo comercial de prospecção (`backend/spector/`) acoplado ao mesmo backend do assistente pessoal, compartilhando `inference_runtime`, `event_bus`, `config_manager` e `db`.

**Solução:** Avaliar se o spector deve permanecer no mesmo repositório/processo. Se for um produto separado, extrair para serviço próprio com fronteira clara (API HTTP ou mensagem). Se for parte integrante, documentar a fronteira entre domínios.

**Arquivos envolvidos:**
- `backend/spector/` (todo o diretório)
- `backend/app/bootstrap.py` (linha 689: `SpectorInference`)
- `services/spector-whatsapp-bridge/` (Node.js)

**Benefício esperado:** Menor acoplamento; superfície de manutenção reduzida para o assistente pessoal; separação clara de domínios.

**Risco:** Média — se o spector estiver em uso ativo, extrair pode quebrar funcionalidade. Mitigação: manter acoplado até haver necessidade clara de separar.

**Incremental:** Sim. Documentar fronteira primeiro, extrair depois.

---

### Mudança 7 — Revisar camadas experimental e não confirmadas (Prioridade 3)

**Problema:** Vários componentes sem evidência de uso no fluxo principal (`intelligence/`, `evolution/`, `autonomy/`, `CognitiveEngine`, `direct_responder`).

**Solução:** Para cada componente, determinar se é usado:
- Se usado: integrar ao fluxo principal ou documentar como ativo.
- Se não usado: marcar como experimental/desativado até ter uso real.

**Arquivos envolvidos:**
- `backend/intelligence/`
- `backend/evolution/`
- `backend/autonomy/`
- `backend/cognition/engine.py`
- `backend/runtime/conversation/conversation_manager.py` (`direct_responder`)

**Benefício esperado:** Menos código morto para manter; clareza sobre o que é realmente ativo.

**Risco:** Baixo — são componentes que não afetam o fluxo principal se não forem usados.

**Incremental:** Sim. Revisar componente por componente.

---

## Ordem Recomendada de Implementação

### Fase 1 — Baixo risco, alto benefício (semanas 1-2)

1. **Unificar configuração de voz:** eliminar `voice-settings.json`, usar apenas `active_voice_config.json`. (`D5`, baixo risco)
2. **Consolidar `_rate_to_length_scale`:** uma única função utilitária. (`D4`, baixo risco)
3. **Consolidar `clean_for_speech` / `LanguagePronunciationController`:** uma única função de preparação de texto falado. (`C3`, baixo risco)

### Fase 2 — Médio risco, alto benefício (semanas 3-6)

4. **Unificar sistema de voz TTS:** `voice.py` delega para `voice_manager`. (`D2`, médio risco)
5. **Consolidar roteador de modelo:** integrar ou remover `ModelSelector`. (`D3`, médio risco)
6. **Consolidar sistemas de ferramentas:** `BaseTools` → `ToolRegistry` + `ExecutionGateway`. (`D9`, médio risco)

### Fase 3 — Alto risco, alto benefício (semanas 7-12)

7. **Unificar caminho de conversação:** um `ChatOrchestrator`, um banco de conversação. (`D1`, alto risco)
8. **Unificar bancos de conversação:** migrar `chat-history.sqlite3` para `oros.sqlite3` (ou vice-versa). (`D4`, alto risco)

### Fase 4 — Avaliação futura (quando houver necessidade real)

9. **Avaliar módulo spector:** separar ou documentar fronteira. (`D7`, prioridade 3)
10. **Revisar camadas experimentais:** `intelligence/`, `evolution/`, `autonomy/`, `CognitiveEngine`. (prioridade 3)

---

## Arquitetura Mínima Necessária

Para preservar todas as funcionalidades atuais, a arquitetura mínima seria:

```
Frontend SPA
    ↓
API Gateway Único (Django views)
    ↓
ChatOrchestrator único (texto + voz + tarefas)
    ↓
Model Router único (DefaultModelRouter)
    ↓
Inference Runtime (Ollama local + fallback cloud)
    ↓
Tool Registry único (shell, web, antigravity, vault, desktop)
    ↓
Execution Gateway (Guardian + aprovação)
    ↓
SQLite único (conversas + tarefas + evidências + conhecimento)
    ↓
Voice Manager único (STT + TTS + config)
    ↓
Voz full-duplex (captura → VAD → ASR → LLM → TTS → playback)
```

Esta arquitetura preserva:
- Conversação por texto e voz
- Seleção e roteamento de modelos
- STT/TTS com Edge/Piper/ElevenLabs
- Execução de ferramentas (shell, web, código, vault, desktop)
- Guardian Gate e aprovações
- Memória e contexto
- Tarefas background
- Persistência em SQLite

E elimina:
- Dois caminhos de conversação
- Dois bancos de conversação
- Dois sistemas de voz (TTS)
- Dois arquivos de configuração de voz
- Dois roteadores de modelo
- Dois sistemas de ferramentas
- Dois sistemas de controle de acesso (Guardian duplicado)

---

**Próximo documento:** `COMPONENT_INVENTORY.md` — Inventário completo de módulos, responsabilidades, dependências, classificações e evidências.

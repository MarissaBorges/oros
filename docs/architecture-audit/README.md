# Auditoria Arquitetural — O.R.O.S.

**Data da auditoria:** 11 de dezembro de 2026  
**Status:** Exclusivamente investigação, documentação e recomendação. Nenhum arquivo de código foi modificado, removido, refatorado ou instalado.

---

## Resumo Executivo

O OROS é um assistente pessoal local-first (estilo JARVIS) para Arch Linux (Hyprland + PipeWire), construído em Python 3.12 + Django, com frontend SPA em vanilla JavaScript. Combina conversação por texto e voz, execução de ferramentas locais (shell, vault Obsidian, desktop Hyprland, código via Antigravity CLI `agy`) e pesquisa web, utilizando modelos locais via Ollama (`qwen2.5:3b`, `qwen3:4b-instruct`) com fallback cloud opcional.

**Estado geral da arquitetura:** funcional, mas com **fragmentação significativa**. Foram identificados dois caminhos de conversação paralelos, dois sistemas de voz, dois roteadores/inferência de modelos, dois bancos de conversação, dois arquivos de configuração de voz, e um módulo comercial (`spector`) coexistindo com o assistente pessoal. O componente "JEV" citado no escopo desta auditoria **não existe** em nenhum arquivo do repositório.

---

## Principais Descobertas

| # | Descoberta | Impacto | Severidade |
|---|------------|---------|------------|
| D1 | Dois caminhos de conversação independentes (`/api/chat` legacy e `/api/runtime/message` modular) que não compartilham estado | Fragmentação da funcionalidade central | Alta |
| D2 | Dois sistemas de voz (legacy `voice.py` + `speech/` e novo `voice_manager/`) com configurações separadas | Duplicação de responsabilidade de TTS/STT | Alta |
| D3 | Dois roteadores de modelo (`DefaultModelRouter` e `ModelSelector`/`ExecutionAdapter` em `intelligence/`) | Duplicação de decisão de modelo | Média |
| D4 | Dois bancos de conversação (`chat-history.sqlite3` legacy e `oros.sqlite3` modular) | Estado de conversação duplicado | Média |
| D5 | Dois arquivos de configuração de voz (`voice-settings.json` e `active_voice_config.json`) | Configuração fragmentada | Média |
| D6 | "JEV" referido na auditoria não existe em nenhum arquivo do repositório | Lacuna entre documentação escopo e realidade | Alta |
| D7 | Módulo `spector` (prospecção comercial/CRM + WhatsApp bridge) acoplado ao mesmo backend do assistente pessoal | Acoplamento de domínios distintos | Média |
| D8 | Fluxos de voz full-duplex (`speech/realtime`) coexistem com endpoints de voz simples (`voice.py`) sem unificação clara | Complexidade de pipeline de voz | Média |

---

## Índice dos Documentos

| Arquivo | Conteúdo |
|---------|----------|
| `README.md` | Este resumo executivo, estado geral, principais descobertas e índice |
| `CURRENT_ARCHITECTURE.md` | Mapeamento detalhado da arquitetura atual, responsabilidades, fluxos reais, referências a arquivos e funções |
| `FLOWCHARTS.md` | Sete diagramas Mermaid obrigatórios (arquitetura geral, fluxo de conversa, pipeline de voz, seleção de modelos, execução de ferramentas, dependências internas, proposta simplificada) |
| `DUPLICATIONS_AND_COMPLEXITY.md` | Responsabilidades duplicadas, abstrações desnecessárias, acoplamento, complexidade sem benefício comprovado |
| `PRESERVE_AND_CONSOLIDATE.md` | Componentes a preservar, a simplificar, possibilidades de consolidação e riscos de alterações |
| `SIMPLIFICATION_PROPOSAL.md` | Arquitetura futura sugerida, princípios, o que permanece, o que muda, ordem recomendada de implementação |
| `COMPONENT_INVENTORY.md` | Inventário de módulos, responsabilidades, dependências, classificações e evidências |

---

## Regras Respeitadas nesta Auditoria

1. Não foram modificados arquivos de código.
2. Não foram removidos arquivos ou funcionalidades.
3. Não foram instaladas dependências.
4. Não foram alteradas configurações.
5. Todas as conclusões referenciam arquivos, classes e funções reais do repositório.
6. Quando algo não pôde ser determinado, está marcado explicitamente como **NÃO CONFIRMADO**.
7. Não foram inventados fluxos que não estejam comprovados pelo código.
8. A arquitetura atual está claramente separada da arquitetura proposta (apenas no último diagrama e em `SIMPLIFICATION_PROPOSAL.md`).

---

**Última atualização:** 11 de dezembro de 2026

# Decisões de integração — 2026-12-03

1. Spector será pacote modular no backend existente; usará `create_application`/Core para execução e SQLite com migrações versionadas. Motivo: evitar runtime e banco paralelos. Estado: planejado, F01/F04.
2. Toda ação externa Spector passará pelo `ExecutionGateway`; aprovação de primeiro contato terá contrato próprio vinculado a conteúdo, canal, destinatário e versão. Motivo: Guardian legado e gateway genérico ainda não representam esse vínculo. Estado: planejado, F13.
3. O provider OpenAI foi adaptado à Responses API em F02, com cliente explícito ou chave de ambiente e `store=false`; o domínio usa `ModelProvider`. O custo por tokens passou a ser calculado e persistido centralmente; teste externo não executado. Estado: implementado e validado offline.
4. Agentes e bus OpenJarvis serão avaliados como adaptadores do Core, sem presumir persistência ou equivalência com o bus OROS. Motivo: `backend/orchestrator.py` instancia seu próprio bus. Estado: pendente, F03.
5. Execução por fases F00–F20, com testes e estado conciso por fase. Motivo: dependências e economia de contexto em `spector.md` §§12, 16, 19. Estado: adotado.

6. O orçamento OpenAI é aplicado no `InferenceRuntime` compartilhado, com reserva e liquidação SQLite por requisição. Preços por modelo ficam em configuração; modelo sem preço é bloqueado. Fallback por erro de orçamento não é permitido. Motivo: limite comum a O.R.O.S. e Spector. Estado: implementado e testado offline em F02.

7. Agentes Spector são perfis sobre `SpectorInference` e `BackgroundExecutionRuntime`; ferramentas usam `ToolRegistry`/`ExecutionGateway` e capacidades explícitas. Motivo: a auditoria não comprovou necessidade de outro runtime OpenJarvis. Estado: implementado e testado offline em F03.

8. O Spector usa o SQLite WAL/migrações do Core, mas possui tabelas próprias para evidências de empresas e conversas com leads, semanticamente distintas dos registros operacionais do Core. Documento/domínio são chaves únicas; nome/localização apenas sugere candidatos. Estado: implementado e testado offline em F04.

9. A base de serviços é editada via `ServiceCatalog` com snapshots imutáveis, versão esperada em cada escrita e arquivamento em vez de exclusão. Busca textual é SQL parametrizado sobre o catálogo atual, com filtro opcional por campanha. A interface inicial usa rota local e CSRF; autenticação/controle de acesso em rede fica pendente antes de exposição externa. Estado: implementado e testado offline em F05.

10. Discovery F06 usa conectores independentes e consultas determinísticas limitadas por tentativas reais. Resultado de busca web sem identidade forte permanece candidato não vinculado; documento/domínio explícitos permitem criar/vincular `Company`, com origem e histórico atômicos. Research/evidências ficam na F07 e hipótese de problema na F08. Estado: implementado e testado offline em F06.

11. Research F07 usa evidências com trecho literal e URL original, prazo de revalidação e estados distintos para observação, confirmação, conflito e ausência. Texto web extraído é observação de fonte, nunca fato empresarial automático; contexto para agente é isolado como dado não confiável. F08 será responsável por hipóteses de problema. Estado: implementado e testado offline em F07.

12. Problem Detection F08 usa regras determinísticas e conservadoras sobre evidências F07 atuais e rastreáveis. Duas fontes independentes sustentam hipótese, que nunca é marcada como fato; impacto exige suporte próprio. Ausência de hipótese sustentada é resultado persistido. Contexto externo permanece isolado. Estado: implementado e testado offline em F08; validação real F07 continua pendente.

13. Service Matching e Qualification F09 usa regras determinísticas sobre hipóteses F08 válidas e serviços `active` F05, com pesos configuráveis (padrão 40/40/20), explicação de pontos positivos/riscos/lacunas e `no_suitable_service` ou `needs_more_research` explícitos. Mudanças no catálogo F05 ou expiração/conflito F07 invalidam o snapshot em `agent_context`. Estado: implementado e testado offline em F09; `SPECTOR-SEC-01` e `SPECTOR-VAL-01` continuam pendentes.

14. Sales Strategy F10 exige qualificação F09 `current_snapshot` com serviço ativo compatível e valida toda mensagem (`validate_message_grounding`) contra promessas não cadastradas, afirmação de hipótese como fato ou prompt injection, mantendo todo `OutreachDraft` em `draft` até F13. Estado: implementado e testado offline em F10 (encerra Etapa 04).

15. Painel F11 centraliza transições de campanha, filtros de oportunidade e eventos persistidos em `spector_opportunity_event` para consumo via SSE (`text/event-stream`) com integração ao `EventBus`, sob loopback + CSRF locais enquanto `SPECTOR-SEC-01` permanece aberta. Estado: implementado e testado offline em F11.

16. Ficha interativa F12 separa estritamente a leitura da ficha (`get_dossier`) de ações de revisão e envio: abrir a ficha nunca altera estado nem dispara envio; `approve_opportunity` marca apenas revisão concluída (`awaiting_approval`), deixando o token vinculado de envio para a F13. Estado: implementado e testado offline em F12.

17. Aprovação F13 emite tokens únicos armazenados apenas como SHA-256 e vinculados ao hash do conteúdo, versão do rascunho, canal e destinatário, com TTL e consumo atômico junto ao `ApprovalManager` (P3) fora da transação SQLite do Spector para evitar contenção de lock; edições no rascunho revogam imediatamente qualquer aprovação ativa. Estado: implementado e testado offline em F13 (encerra Etapa 05 / MVP Funcional).

18. Canais F14 isolam o serviço de bot do WhatsApp Web atrás de `ChannelAdapter`/`WhatsAppWebBotAdapter`, mantendo segredos somente em variáveis de ambiente e exigindo consumo prévio da aprovação F13 e `idempotency_key` único na tabela `spector_outbox_message` antes de disparar o primeiro contato. Estado: implementado e testado offline em F14.

19. Conversas F15 iniciam por padrão em `approve_each`, validam toda resposta automática via `validate_message_grounding` contra o serviço F05 e suspendem automação imediatamente em recusa, interesse comercial, negociação ou dúvida fora da base. Estado: implementado e testado offline em F15.

20. Human Handoff F16 reutiliza `spector_handoff` sem migração extra, pausa automação/cancela fila outbox antes de emitir evento único `spector.human_handoff_required` e bloqueia automação durante `human_only` até resolução explícita por ator humano. Estado: implementado e testado offline em F16.

21. Proteção de envio F17 centraliza atrasos variáveis, cadência inter-destinatários, limites diários, supressão global entre campanhas e suspensão automática >= 24h em `OutreachPolicyGuard`, conectada obrigatoriamente antes de todo despacho em `OutreachDispatcher`. Estado: implementado e testado offline em F17 (encerra Etapa 06 / Marco 2).

22. Analytics F18 calcula todas as métricas do funil diretamente do SQLite e lê tokens/custos do ledger compartilhado `model_usage`, registrando correlação ponta a ponta em `spector_trace_span` imutável. Estado: implementado e testado offline em F18.
23. Segurança F19 usa `SpectorSecurityService` com tokens de operador `spector_tok_*` (persistidos apenas como SHA-256 em `spector_operator_token`), RBAC em 4 papéis (`viewer`, `operator`, `approver`, `admin`), sessão assinada (`HttpOnly; SameSite=Strict`), proteção SSRF (`validate_public_url`), redação de segredos, isolamento de prompt injection e apagamento LGPD (`erase_contact_data`) que anonimiza PII preservando `spector_suppression_list` e trilha imutável `spector_lgpd_request`, encerrando `SPECTOR-SEC-01`. Estado: implementado e testado offline em F19.
24. Liberação F20 valida o ciclo comercial completo de 16 etapas em `tests/spector/test_e2e_release_f20.py` com reinício real da aplicação (`create_application`), documenta operação em `docs/spector/OPERATIONS.md` e mantém explícitas as pendências externas (`SPECTOR-VAL-01`, bot WhatsApp Web real e inspeção visual em navegador). Estado: concluído offline em F20.

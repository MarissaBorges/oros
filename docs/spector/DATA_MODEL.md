# Modelo de dados Spector — F04

Fonte: `spector.md` §5 e §13 F04. Banco: o mesmo SQLite WAL do Core, migração versionada `v006_spector_foundation.py`. O Django atual usa rotas sem ORM; F04 segue `SQLiteDatabase`/`MigrationRunner` e disponibiliza `SpectorRepository` em `OrosApplication.spector_repository`.

## Entidades e relações

- `Campaign`: objetivo, público, região, configuração e estado; serviços associados por `spector_campaign_service` e empresas descobertas por `spector_campaign_company`, ambos com FKs e vínculo idempotente.
- `Company`: identidade, domínio, localização e canais. `document_key` normalizado e `website_domain` sem `www` são únicos quando presentes. Nomes iguais não são mesclados. `company_candidates` retorna coincidências exatas de nome e localização para revisão.
- `Contact`: pertence a uma empresa, pode apontar para evidência da mesma empresa e começa com `consent_status=unknown`.
- `Evidence`: observação comercial ligada à empresa e opcionalmente campanha, com fonte, confiança, datas e verificação. É distinta de `backend.contracts.evidence.Evidence`, que prova execução operacional.
- `ProblemHypothesis`: empresa/campanha, grau de confiança, status explícito e evidências por tabela relacional. Hipótese marcada `verified` exige ao menos uma evidência. A relação exige a mesma empresa e campanha.
- `LeadQualification`: pontuações e justificativa históricas. O cálculo determinístico e os pesos pertencem à F09; F04 persiste resultados, não atribui score por modelo.
- `OutreachDraft`: empresa, campanha e vínculos opcionais a contato, serviço e hipótese. O repositório bloqueia aprovação e envio até os fluxos governados F13/F14.
- `Conversation` e `ConversationMessage`: diálogo externo com potencial cliente e mensagens imutáveis. São distintos das sessões usuário↔O.R.O.S. do Core.
- `Handoff`: pedido de transferência humana ligado à conversa.
- `Service` e `ServiceVersion`: catálogo comercial e snapshots numerados. Cada `save(Service)` cria nova versão imutável; F05 expõe cadastro, edição com versão esperada, busca e arquivamento sem apagar histórico.

## Integridade e histórico

- FKs SQLite habilitadas, checks de estados/faixas, índices de busca e unicidade parcial de documento, domínio e IDs externos.
- Triggers validam vínculos entre empresa, contato, evidência, hipótese e conversa mesmo em escrita SQL direta. Mensagens, versões de serviço e histórico são imutáveis no banco.
- `SpectorRepository.save` opera em transação: registro, vínculos, snapshot de histórico e versão de serviço são gravados juntos ou revertidos juntos. `spector_record_history` registra criação e atualização.
- Deduplicação automática usa apenas documento normalizado ou domínio. Combinação nome/localização indica candidatos; não autoriza fusão automática.
- F06 acrescenta execução/consultas/hits de discovery na migração 7. Cada hit preserva fonte, URL, consulta, qualidade e decisão; `company_id` pode ser nulo quando a identidade é fraca ou conflitante. Limites e estado de retomada persistem. Essa origem ainda não é `Evidence` verificada da F07.
- F07 acrescenta execução/jobs/afirmações vinculadas à `Evidence` comercial na migração 8. Um job sem resultado é registrado como `no_result`, sem criar evidência fictícia. Afirmações guardam trecho literal, URL, hash e prazo de revalidação; conflitos e confirmações atualizam o status da evidência com histórico.
- F08 acrescenta avaliações imutáveis e vínculo à `ProblemHypothesis` na migração 9. A avaliação pode registrar `no_supported_hypothesis` ou `insufficient_evidence` sem criar hipótese. Hipóteses sempre permanecem hipóteses, com suporte, confiança determinística, lacunas e impacto qualitativo apenas quando sustentado.
- F09 acrescenta avaliações imutáveis de qualificação (`spector_qualification_assessment`) e correspondências versionadas de serviço (`spector_service_match`) na migração 10, ligadas a `spector_lead_qualification` e `spector_problem_assessment` com histórico e triggers contra alteração/exclusão.
- F10 acrescenta estratégias comerciais imutáveis (`spector_sales_strategy`) na migração 11, ligadas a `spector_qualification_assessment`, `spector_problem_hypothesis`, `spector_service` (com versão) e `spector_outreach_draft`.
- F11 acrescenta estado explícito de oportunidade (`spector_opportunity_state`, 13 estados da §8.3) e log imutável de eventos (`spector_opportunity_event`) na migração 12.
- F12 consome as visões F04–F11 de forma somente leitura na abertura e registra correções em `Company`, edições em `OutreachDraft`, transições em `spector_opportunity_state` e eventos em `spector_opportunity_event`, sem nova migração.
- F13 acrescenta aprovações de envio de uso único (`spector_send_approval`) e auditoria imutável (`spector_send_approval_audit`) na migração 13, vinculadas ao hash de conteúdo/versão/canal/destinatário e ao `ApprovalManager` do Core.
- F14 acrescenta fila de envio persistente (`spector_outbox_message`) e deduplicação de webhooks (`spector_webhook_event`) na migração 14, garantindo idempotência de envio e recepção.
- F15 acrescenta controle persistente do modo de atendimento por conversa (`spector_conversation_control`) na migração 15 (`auto_authorized`, `approve_each`, `human_only`, pausa e contagem de respostas).
- F16 reutiliza `spector_handoff` (migração 6) e atualiza `spector_conversation_control`/`spector_opportunity_state` ao transferir e resolver atendimentos humanos, sem nova migração.
- F17 acrescenta lista global de supressão (`spector_suppression_list`), máquina de estado de proteção (`spector_protection_state`), auditoria imutável (`spector_protection_audit`) e telemetria de entregas/recusas (`spector_delivery_telemetry`) na migração 16.
- F18 acrescenta spans imutáveis (`spector_trace_span`) na migração 17 para correlacionar execuções e consultar métricas agregadas com `model_usage`.
- F19 acrescenta `spector_operator_token` (somente hash SHA-256 e papel RBAC) e `spector_lgpd_request` imutável na migração 18 para autenticação local e trilha auditável de apagamento LGPD com preservação de supressão.

## Limites desta fase

- Sem migração de dados antigos, pois não havia tabelas comerciais. Nenhuma tabela Core foi removida ou alterada.
- F04 foi persistência e contratos. F05 adicionou API/tela apenas para a base de serviços. F09–F13 concluíram matching, estratégia, painel, ficha interativa e aprovação vinculada de envio; F14+ implementarão canais, conversas, handoff e políticas de envio.
- PII em contatos ainda depende das políticas de retenção/privacidade da F19; F04 não coleta nem envia dados.

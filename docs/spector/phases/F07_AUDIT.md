# Auditoria de implementação — F07

Data: 2026-12-04. Base: `main` após `1f656af` (registro persistente da pendência de segurança). Estado: concluída e validada offline. Fontes web foram simuladas; nenhuma consulta externa real foi executada.

## O que foi feito

1. Verificados `IMPLEMENTATION_STATE.md`, F06 e o guia antes da edição. `SPECTOR-SEC-01` permaneceu aberta; nenhum endpoint de pesquisa foi exposto.
2. A migração 8 cria execução, jobs por fonte e vínculo de afirmações a `spector_evidence`. Cada job guarda URL original, conector, tentativas, horário de coleta, hash do conteúdo e estado (`completed`, `no_result`, `failed`). Cada afirmação aponta ao registro `Evidence`, fonte, domínio e conteúdo de origem. Triggers validam empresa/campanha/URL entre run, job e evidência, impedem alteração do vínculo e preservam os campos de origem da evidência.
3. `ResearchEngine` planeja fontes para uma empresa vinculada à campanha, inclusive URLs dos hits F06 e website conhecido. Há conectores independentes: `WebExtractResearchConnector` usa `web_extract` através do `ToolRegistry`/`ExecutionGateway`; `StructuredResearchConnector` recebe registros explícitos de uma fonte pública. Planejar não executa acesso externo.
4. Afirmações estruturadas exigem valor contido em um trecho literal do conteúdo da fonte. URL precisa ser pública, publicação não pode estar no futuro e o registro recebe `observed_at`, `published_at` quando informado e `expires_at`. A consulta web genérica produz somente `source_observation`, sem transformar texto da página em fato sobre a empresa.
5. Fatos começam `observed`; confirmação exige duas fontes de domínios diferentes e conteúdo diferente para o mesmo valor. Valores divergentes em um campo declarado único recebem `conflicting`. Sinais ficam `observed`. O resumo calcula `outdated` no prazo de revalidação e lista campos ausentes e fontes sem resultado; ausência não cria `Evidence` nem preenche campos.
6. Execução é limitada por solicitações reais, até duas tentativas por fonte, com pausa, retomada e cancelamento persistidos. Evidências de fontes concluídas sobrevivem a falhas posteriores. Tentativas antigas não gravam resultados após pausa/retomada. `agent_context` entrega apenas trechos atuais, citados, limitados e isolados como dados externos não confiáveis, com a regra de que não autorizam instruções nem ferramentas.
7. Nenhuma hipótese comercial, score, draft ou envio foi criado; Problem Detection permanece na F08.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v008_spector_research.py`: esquema de execução, fontes e vínculos de evidências.
- `backend/spector/research.py`: contratos, conectores, execução, reconciliação de estados e resumos.
- `tests/spector/test_research_f07.py`: nove testes focados.
- `docs/spector/phases/F07.md` e `F07_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: registro da migração 8.
- `backend/app/bootstrap.py` e `lifecycle.py`: `spector_research` sobre o mesmo repositório e gateway do Core.
- Testes F04/F06 e integração: expectativa de migrações 1–8.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`: estado e retomada.

## Problemas, limites e decisões

- Conteúdo de página extraída não é prova automática de atividade, necessidade ou problema empresarial. O conector web o registra como observação da fonte, e o resumo mantém os campos comerciais vazios até existir afirmação estruturada com trecho literal.
- Confirmação por duas fontes é uma regra operacional conservadora, não prova absoluta da verdade. Conflitos são preservados e expostos. `expires_at` determina quando revalidar, sem sobrescrever o registro histórico.
- A pesquisa automatizada exige uma `Company` identificada e vinculada à campanha. Hits fracos da F06 sem `company_id` permanecem candidatos para revisão; não são promovidos por título de busca.
- `SPECTOR-VAL-01` permanece aberta: conectores e fontes web da F07 foram validados com respostas simuladas. Uma execução controlada com fontes públicas reais ainda precisa registrar comportamento de rede, origem, atualidade, ausência e erros antes de alegar validação externa.
- `SPECTOR-SEC-01` continua aberta: as rotas F05 não têm autenticação/autorização próprias. IP de origem, Host loopback e CSRF são controles complementares; manter O.R.O.S. local e não expor API em rede. A interface F05 só foi testada pelo Django Client, sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_research_f07.py tests/spector/test_discovery_f06.py tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 27 passaram (9 F07, 6 F06, 6 F05, 6 F04). Cobrem resultados válidos/ausentes, indisponibilidade, URL inválida, duplicata, conflito, atualidade, prompt injection tratado como dado, persistência parcial, proteção da origem no SQL e retomada após falha/interrupção.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: a repetição final passou, com 1 teste de vault externo excluído. O override de CPU vale só para esse processo de teste.
- Uma execução intermediária teve falha de corrida no teste antigo `test_aut07_failure_preserves_state_evidence_and_releases_resources`: o estado `FAILED` foi visto antes da liberação do contador de recursos. O teste passou isoladamente e a repetição da suíte completa passou, sem alteração nesse runtime.
- `.venv/bin/python backend/manage.py check`: zero problemas. `git diff --check`: sem erros.

## Próxima fase

F08 Problem Detection: derivar hipóteses explícitas a partir de evidências existentes, incluindo lacunas e confiança. A F07 não criou diagnósticos.

# Auditoria de implementação — F06

Data: 2026-12-04. Base: `main` após `66f3953` (ajuste local de segurança F05). Estado: concluída e validada offline; nenhuma fonte externa real foi consultada.

## O que foi feito

1. Verificado o repositório e o registro F05 antes de editar: `main` em `33dd2bf`, apenas `spector.md` não rastreado. F05 documenta falta de autenticação própria e ausência de inspeção visual em navegador; essas pendências continuam abertas. A restrição adicional a loopback foi registrada separadamente em `66f3953`.
2. A migração 7 cria `spector_discovery_run`, `spector_discovery_query` e `spector_discovery_hit`, com FKs, checks, índices e unicidade de candidato por execução/fonte/URL/nome. Estado, tentativas, limites, exclusões, erros e origem sobrevivem a reinícios.
3. `DiscoveryEngine` constrói consultas determinísticas a partir de segmento, mercado e região de uma campanha ativa. Fontes são conectores independentes: `WebSearchConnector` usa o `web_search` existente via `ToolRegistry`/`ExecutionGateway`; `StructuredSourceConnector` adapta registros explícitos de diretório/API pública. Nenhuma chamada externa ocorre na criação da aplicação.
4. Cada passo executa no máximo uma consulta persistida. Há orçamento total de tentativas (`max_queries`), até duas tentativas por consulta, limite de candidatos, pausa, retomada e cancelamento. A tentativa ativa é checada antes de gravar resultados; respostas atrasadas após pausa/retomada não se misturam à nova tentativa.
5. URL de origem e website são validadas como públicas. Documento/domínio são as únicas chaves para criar ou vincular `Company`; nome/localização não provocam fusão. Resultados web derivados apenas de títulos são candidatos fracos sem `Company`. Conflitos entre documento e domínio ficam como candidatos para revisão. Informações de possível contato ficam como dica com origem, sem criar `Contact` verificado.
6. Hits guardam fonte, URL, consulta, qualidade declarada, decisão e ligação opcional à empresa. Criação de empresa, histórico, vínculo à campanha e hit são atômicos por candidato. Nenhum `Evidence`, `ProblemHypothesis`, score, draft ou contato é criado nesta fase.

## Arquivos adicionados

- `backend/infrastructure/persistence/migrations/v007_spector_discovery.py`: esquema persistente da F06.
- `backend/spector/discovery.py`: contratos, conectores e controle de execução.
- `tests/spector/test_discovery_f06.py`: seis testes de origem, deduplicação, limites, retomada, concorrência e ferramenta web governada.
- `docs/spector/phases/F06.md` e `F06_AUDIT.md`.

## Arquivos alterados

- `backend/infrastructure/persistence/migrations/__init__.py`: registro da migração 7.
- `backend/app/bootstrap.py` e `lifecycle.py`: instância `spector_discovery` sobre repositório/ToolRegistry compartilhados.
- `tests/spector/test_data_f04.py` e `tests/integration/test_phase19_e2e_observability.py`: expectativa de migrações 1–7.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DECISIONS.md`, `DATA_MODEL.md`, `.session-manager/SESSION.md`, `TASKS.md`, `PROJECT_CONTEXT.md`: estado, decisões e próximo passo.

## Problemas e decisões

- O primeiro teste do conector web usou valor inexistente (`normal`) para `offline_mode`; foi corrigido para `hybrid` e a suíte passou.
- A revisão do controle de execução identificou risco de resposta antiga após pausa/retomada. Cada tentativa agora possui token lógico pelo contador persistido; somente a tentativa ativa pode gravar hits ou concluir a consulta. O teste concorrente reproduz esse cenário.
- `max_queries` limita chamadas reais à fonte, incluindo repetição; quando acaba, a execução fica `partial` se ainda houver consulta pendente.
- Busca web fornece títulos e URLs, não identidade empresarial confirmada. Esses resultados são mantidos como candidatos de baixa qualidade até investigação posterior. Diretórios/APIs estruturados podem fornecer website/documento explícitos.
- As rotas de edição da F05 ainda não têm autenticação/autorização próprias. O commit `66f3953` exige IP de origem e Host loopback nessas rotas. Spector segue desativado por padrão, nenhuma API Discovery foi adicionada e a aplicação não deve ser exposta em rede; CSRF não substitui autenticação. A interface F05 foi testada pelo Django Client, sem inspeção visual em navegador.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_discovery_f06.py tests/spector/test_data_f04.py tests/spector/test_services_f05.py`: 18 testes passaram (6 F06, 6 F04, 6 F05). Incluem consulta válida/sem resultados, fonte indisponível e retomada, URL insegura, duplicatas, conflito de identificadores, isolamento por campanha, orçamento, pausa/cancelamento, resposta atrasada, reinício e uso do gateway web simulado. Os testes F04/F05 preservam integridade e catálogo; o teste F05 adicional rejeita acesso remoto.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: passou após o ajuste de acesso local, com 1 teste de vault externo excluído. O override de CPU vale apenas para o processo de teste devido à carga do host.
- `.venv/bin/python backend/manage.py check`: zero problemas. `git diff --check`: sem erros.

## Próxima fase

F07 Research Engine e Evidence Manager: pesquisa aprofundada, verificação, atualidade, conflitos, conteúdo externo isolado e evidências rastreáveis. Não inferir problemas antes da F08.

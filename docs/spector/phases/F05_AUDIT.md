# Auditoria de implementação — F05

Data: 2026-12-03. Base: `main` após `1ab1618` (F04). Estado: concluída e validada offline. Nenhum dado existente foi migrado ou apagado.

## O que foi feito

1. Criado `ServiceCatalog` sobre o repositório da F04 para cadastrar, editar, arquivar, recuperar versões e buscar serviços. O catálogo usa os campos já persistidos para documentação, cases, problemas resolvidos, benefícios, entregáveis, requisitos, limitações, preço, argumentos, objeções e respostas.
2. Ativação exige resumo, documentação, problemas, benefícios e entregáveis. Listas rejeitam itens vazios; campos não previstos são rejeitados. Slug pode ser gerado a partir do nome com normalização de acentos.
3. Edição exige `expected_version` e compara a versão dentro da mesma transação que salva registro, histórico e snapshot. Uma edição obsoleta recebe conflito HTTP 409. Arquivamento cria nova versão; registros arquivados continuam consultáveis e não podem ser editados ou reativados por este fluxo.
4. Busca textual usa SQL parametrizado com escape de `%` e `_`, procura nos campos comerciais e pode filtrar serviços associados a uma campanha. Arquivados são ocultos por padrão.
5. Criadas rotas Django para coleção, detalhe, versões, arquivamento e página de edição. A página oferece busca, formulário, estado, histórico e mensagens de erro. Escritas usam proteção CSRF e limite de corpo. As rotas exigem `spector.enabled=true`.

## Arquivos adicionados

- `backend/spector/services.py`: regras e operações do catálogo.
- `backend/spector/services.html`: interface inicial de alimentação e edição.
- `tests/spector/test_services_f05.py`: cinco testes originais de catálogo, HTTP/CSRF e recuperação; sexto teste de bloqueio remoto adicionado em 2026-12-04.
- `docs/spector/phases/F05.md` e `F05_AUDIT.md`.

## Arquivos alterados

- `backend/spector/repository.py`: comparação transacional da versão esperada na edição de serviços.
- `backend/spector/views.py` e `urls.py`: API e página local.
- `docs/spector/IMPLEMENTATION_STATE.md`, `DATA_MODEL.md`, `DECISIONS.md`, `.session-manager/SESSION.md`, `TASKS.md` e `PROJECT_CONTEXT.md`: estado e decisões.

## Problemas e decisões

- Os dois testes HTTP falharam inicialmente porque a suíte não configurava `DJANGO_SETTINGS_MODULE`; o setup foi incluído no arquivo de teste e os testes passaram.
- Não existe exclusão física de serviços: o arquivamento substitui essa operação para cumprir preservação histórica. O CRUD das demais entidades da Etapa 02 continua no repositório F04; seus testes de integridade, deduplicação e reinício foram repetidos com a F05.
- O Spector está desativado por padrão. A API e a tela foram verificadas pelo Django Client; ainda não houve inspeção visual manual em navegador. O projeto não oferece autenticação própria nessas rotas; antes de exposição em rede, controle de acesso precisa ser implementado. CSRF impede escritas cruzadas em navegador, mas não é autenticação.
- Correção posterior (2026-12-04): as rotas do catálogo exigem IP de origem loopback e Host local, com teste de rejeição remota. Isso reduz a superfície até existir autenticação/autorização; não substitui esses controles nem autoriza exposição em rede.

## Evidências

- `.venv/bin/pytest -q tests/spector/test_services_f05.py tests/spector/test_data_f04.py`: 11 testes passaram na entrega original (5 F05 e 6 F04). Cobrem versões imutáveis, conflito de edição, arquivamento, busca por conteúdo e filtro por campanha, caracteres de busca literais, dados obrigatórios, unicidade de slug, reabertura do banco, API, CSRF, estado desativado e integridade das 12 entidades F04. O teste posterior de acesso remoto passou isolado com os demais testes F05.
- `OROS_CFG__RESOURCES__MAX_CPU_PERCENT=100 .venv/bin/pytest -q --ignore=vendor --deselect=tests/test_api.py::test_vault_notes_endpoint`: passou; 1 teste de vault externo excluído. O override de CPU vale apenas para o processo de teste devido à carga do host.
- `.venv/bin/python backend/manage.py check`: zero problemas. `git diff --check`: sem erros.
- `node --check` no JavaScript extraído de `services.html`: sintaxe válida.

## Próxima fase

F06 Discovery Engine: fontes, consultas, extração, normalização, deduplicação, origem, limites e controle de execução. Sem envio comercial nesta fase.

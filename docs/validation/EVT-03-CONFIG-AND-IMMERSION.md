# EVT-03 — Configuração visual e abertura imersiva

Atualizado em 2026-12-18. Estado: **em andamento; critérios de aceite pendentes**.

## Implementado nesta sessão

- Seleção de monitor segue Config explícita → primário reportado (`primary`/`isPrimary` ou `OROS_PRIMARY_MONITOR`) → `focused` → primeiro monitor disponível. A origem (`config`, `environment-primary`, `focused` ou `fallback`) e o identificador são registrados no log `event presentation monitor selected`.
- A seção **Boot & Boas-vindas** agrupa boot/núcleo, boas-vindas e abertura das apresentações, mantendo controles de sistema e de apresentação distintos.
- **Avançado** recebe blur, opacidade, saturação, intensidade/cor/estilo de glow, alvos de blur e velocidade global. Os valores persistidos não foram migrados nem redefinidos.
- Previews dos quatro indicadores e sequência de abertura usam os renderizadores existentes, atualizam as cores sem remontagem e pausam canvases fora da viewport. Reprodução explícita reinicia o núcleo; sequência de abertura permanece isolada na Config.
- Comparação com conteúdo demonstrativo comum adicionada para os sete layouts existentes. Nenhum layout foi removido. Diferenças e sugestão inicial estão junto à comparação na Config.
- Roteiro de teste físico e recuperação independente em [EVT-03-PHYSICAL-TESTS.md](EVT-03-PHYSICAL-TESTS.md).

## Validação efetivamente realizada

- `tests/events/test_presentation_window.py` e `tests/events/test_event_visual_prefs.py`: **5 passed** (inclui a precedência de monitor).
- `tests/events`: **26 passed**; `node --test tests/frontend/test_event_presentation.mjs`: **1 passed**.
- `node --check frontend/js/views/config.js` e `node --check frontend/js/event-intro.js`: passaram.
- `node --test tests/frontend/test_event_presentation.mjs`: **1 passed**.
- Teste visual em Chromium, comparação de pixels com `OROS_DESIGN_SPEC`, fullscreen real no Hyprland, continuidade em duas apresentações e recuperação física **não validados nesta sessão**.
- Não foi suspenso monitor. Casos físicos aguardam sessão assistida autorizada.
- O host do navegador não estava disponível e `HYPRLAND_INSTANCE_SIGNATURE` não estava presente. Deixei um servidor estático de frontend ativo em `http://127.0.0.1:8765/#config` (processo nesta sessão); a sandbox não permitiu confirmar o GET local e o backend Django na porta 8000 permanece indisponível. Se a porta estiver acessível no navegador local, abra a aba **Boot & Boas-vindas** e use **Reproduzir abertura e transição**; esse preview só usa `mountEventIntro`/`mountOrosLoader` e não chama execução de evento, coleta ou LLM. Ações que dependem das APIs, fullscreen real e monitores ainda não funcionam no frontend estático.

## Previews e divergências pendentes

- Foram adicionados/reunidos previews do loader de núcleo, quatro indicadores e sequência Dissolve + Expansion, mais uma comparação de geometria para todos os layouts.
- A comparação de layouts reutiliza a grade CSS e conteúdo demonstrativo comum, mas cartões são miniaturas representativas; ainda não renderiza o Dashboard completo via o mesmo renderer de produção.
- A auditoria integral de opções visuais não foi concluída: estilos individuais de Boot/boas-vindas, variantes do Dashboard, fundos, notificações, animações e parâmetros de partículas ainda precisam de previews representativos. Densidade de partículas não foi localizada nem movida nesta alteração.
- Fidelidade exata com `carregamento_nucleo_oros.html`, os quatro movimentos de `motion_brandbook_load.html`, o núcleo original do Dashboard e o desaparecimento total do núcleo requer captura comparativa em runtime. O código declara Dissolve + Expansion; isso sozinho não comprova fidelidade visual.
- A opção de suspender monitor segue desligada nos testes desta etapa; recuperação do processo de guarda ainda precisa de exercício físico.

## Testes físicos pendentes

Executar, após autorização, cada caso listado no roteiro: seleção monitor principal/manual, fullscreen, preservação de outras janelas Chrome, continuidade, suspensão, encerramento normal, cancelamento, encerramento inesperado, falha do launcher e guarda. Critério de conclusão continua pendente até evidências visuais e de recuperação.

## Regressão e riscos residuais

- A comparação individual em [EVT-03-REGRESSION-COMPARISON.csv](EVT-03-REGRESSION-COMPARISON.csv) usa os logs de baseline e da regressão completa corrigida: **92 mesmas ocorrências** (mesma falha/erro), **4 ausentes no run atual** e **21 novas ocorrências no run atual**. As 4 ausentes (`tests/tools/test_antigravity_adapter_e2.py`, `test_evidence_honesty_e2.py` e dois casos de `test_terminal_specialist_e2.py`) foram repetidas individualmente: **4 passed**. Nenhum dos 92 pares mudou de tipo.
- Das 21 ocorrências novas no full run, 6 pertencem a `tests/events/test_event_runner.py`; todas passaram na execução focada de `tests/events` (**26 passed**), então estão classificadas como sensíveis a carga/ordem, sem regressão EVT-03 confirmada. As 15 restantes estão em integração/voz fora do escopo desta frente; foram registradas como inconclusivas e não houve alterações nesses módulos/testes.
- Regressão completa com sumário: **748 testes, 609 passed, 26 skipped, 52 failed, 61 errors** em `278.79s`. Baseline: **742, 620 passed, 26 skipped, 35 failed, 61 errors**. Diferença: +6 testes, -11 passes, +17 falhas, erros/skips sem mudança. Log: `/tmp/oros_evt03_regression_addopts_20261218.txt`.
- Causa do sumário ausente no run anterior: `pyproject.toml` define `addopts = "-q"`; invocar `python -m pytest -q` somou outra opção de quiet (`-qq`) e omitiu o rodapé. A regressão refeita com `-o addopts='' -q` mostrou o resumo agregado. A checagem curta confirmou que a forma explícita mantém resumo normal.
- Risco: Hyprland não estava ativo nesta sessão. O primário é selecionado por `primary`/`isPrimary` reportado ou `OROS_PRIMARY_MONITOR`; sem esses dados a escolha segue para monitor focado e depois primeiro disponível. Origem e nome da saída são registrados no log.

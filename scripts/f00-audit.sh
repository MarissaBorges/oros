#!/usr/bin/env bash
# O.R.O.S. Interface v2 - F00: Auditoria do frontend (somente leitura)
# Uso: ./scripts/f00-audit.sh [/caminho/do/repositorio] [saida.md]
set -u
ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
OUT="${2:-F00-audit-report.md}"
cd "$ROOT" || { echo "Diretório inválido: $ROOT"; exit 1; }

EXCL='--exclude-dir=node_modules --exclude-dir=.git --exclude-dir=dist --exclude-dir=build --exclude-dir=.next --exclude-dir=__pycache__ --exclude-dir=.venv --exclude-dir=venv --exclude-dir=target'
SRC='--include=*.ts --include=*.tsx --include=*.js --include=*.jsx --include=*.vue --include=*.svelte --include=*.py --include=*.rs --include=*.html --include=*.css'

sec() { printf '\n## %s\n\n' "$1" >> "$OUT"; }
blk() { printf '```\n' >> "$OUT"; cat >> "$OUT"; printf '```\n' >> "$OUT"; }
g()   { grep -rIn $EXCL $SRC -E "$1" . 2>/dev/null | head -"${2:-25}"; }
cnt() { grep -rIl $EXCL $SRC -E "$1" . 2>/dev/null | wc -l; }

: > "$OUT"
echo "# F00 — Relatório de auditoria (gerado automaticamente)" >> "$OUT"
echo "" >> "$OUT"
echo "- Data: $(date -Iseconds)" >> "$OUT"
echo "- Raiz: $(pwd)" >> "$OUT"
echo "- Aviso: achados por heurística (grep). Itens marcados [VERIFICAR] exigem confirmação manual." >> "$OUT"

sec "1. Repositório"
{ git rev-parse --abbrev-ref HEAD 2>/dev/null | sed 's/^/branch: /'
  git log -5 --pretty='%h %ad %s' --date=short 2>/dev/null
  git status --short 2>/dev/null | head -20; } | blk
echo "Estrutura (2 níveis):" >> "$OUT"
find . -maxdepth 2 -not -path '*/node_modules*' -not -path '*/.git/*' -not -path '*/dist/*' -not -path '*/__pycache__*' -not -path '*/.venv*' | sort | head -150 | blk

sec "2. Framework, bibliotecas e build"
for f in $(find . -name package.json -not -path '*/node_modules/*' | head -10); do
  echo "### $f" >> "$OUT"
  { grep -E '"(name|version|type)"' "$f" | head -3
    echo "--- scripts"; sed -n '/"scripts"/,/}/p' "$f"
    echo "--- dependencies"; sed -n '/"dependencies"/,/}/p' "$f"
    echo "--- devDependencies"; sed -n '/"devDependencies"/,/}/p' "$f"; } | blk
done
echo "Arquivos de configuração:" >> "$OUT"
find . -maxdepth 3 \( -name 'vite.config.*' -o -name 'webpack.config.*' -o -name 'next.config.*' -o -name 'tsconfig*.json' -o -name 'tailwind.config.*' -o -name 'postcss.config.*' -o -name '.eslintrc*' -o -name 'eslint.config.*' -o -name '.prettierrc*' -o -name 'vitest.config.*' -o -name 'jest.config.*' -o -name 'playwright.config.*' -o -name 'cypress.config.*' -o -name 'Cargo.toml' -o -name 'tauri.conf.json' -o -name 'electron*' -o -name 'pyproject.toml' -o -name 'requirements*.txt' -o -name 'Dockerfile*' -o -name 'docker-compose*' \) -not -path '*/node_modules/*' | sort | blk
echo "Lockfiles:" >> "$OUT"
find . -maxdepth 3 \( -name 'package-lock.json' -o -name 'pnpm-lock.yaml' -o -name 'yarn.lock' -o -name 'bun.lockb' -o -name 'Cargo.lock' -o -name 'poetry.lock' \) -not -path '*/node_modules/*' | blk

sec "3. Rotas, páginas e componentes"
{ echo "# padrões de rota"; g "(createBrowserRouter|createHashRouter|<Route |path:\s*['\"]/|app\.(get|post|websocket)\(|@(app|router)\.(get|post|websocket)|vue-router|createRouter)" 40; } | blk
echo "Diretórios candidatos (pages/routes/views/components/modules):" >> "$OUT"
find . -type d \( -name pages -o -name routes -o -name views -o -name components -o -name modules -o -name features -o -name screens \) -not -path '*/node_modules/*' | while read d; do echo "$d ($(find "$d" -type f | wc -l) arquivos)"; done | blk
echo "Contagem de arquivos por extensão:" >> "$OUT"
find . -type f -not -path '*/node_modules/*' -not -path '*/.git/*' -not -path '*/dist/*' | sed -n 's/.*\.\([A-Za-z0-9]*\)$/\1/p' | sort | uniq -c | sort -rn | head -15 | blk

sec "4. Temas e personalização"
{ g "(createTheme|ThemeProvider|data-theme|prefers-color-scheme|--color-|:root\s*\{|theme\.(ts|js)|useTheme|tailwind\.config)" 30; } | blk
echo "Arquivos de CSS/tema:" >> "$OUT"
find . \( -iname '*theme*' -o -iname '*token*' -o -iname 'variables*.css' \) -not -path '*/node_modules/*' -not -path '*/.git/*' | head -30 | blk

sec "5. Visual sináptico-orbital / organismo"
{ g "(synap|orbit|organism|organismo|particle|three(\.js)?|THREE\.|<canvas|WebGL|requestAnimationFrame|@react-three|pixi)" 40; } | blk

sec "6. Integração com Core e InferenceRuntime"
{ g "(InferenceRuntime|inference_runtime|inferenceRuntime)" 30
  echo "--- Core"; g "(core[/_.-]|/core|Core\b)" 20; } | blk

sec "7. Comunicação com backend"
{ echo "# fetch/axios/ws/SSE"
  g "(fetch\(|axios|new WebSocket|EventSource|socket\.io|grpc|trpc|invoke\(|ipcRenderer|ipcMain|__TAURI__)" 50
  echo "--- URLs/portas fixas"; g "(localhost|127\.0\.0\.1|ws://|wss://|:[0-9]{4,5}/)" 25; } | blk
echo "Arquivos .env / exemplos:" >> "$OUT"
find . -maxdepth 3 -name '.env*' -not -path '*/node_modules/*' | sed 's/$/  (conteúdo NÃO listado)/' | blk
echo "Backend / API (FastAPI/Express/etc.):" >> "$OUT"
{ g "(FastAPI\(|express\(\)|Flask\(|APIRouter|fastify|uvicorn|axum|actix)" 15; } | blk

sec "8. Persistência, autenticação e configurações"
{ echo "# storage no frontend"; g "(localStorage|sessionStorage|indexedDB|IndexedDB|zustand/middleware.*persist|redux-persist)" 25
  echo "--- banco/arquivos no backend"; g "(sqlite|SQLAlchemy|sqlalchemy|postgres|redis|leveldb|\.db['\"]|json\.dump|open\(.*['\"]w)" 25
  echo "--- auth"; g "(auth|jwt|token|login|session|cookie|bearer)" 20; } | blk

sec "9. Funcionalidades simuladas / sem integração real"
{ g "(mock|Mock|fake|Fake|dummy|placeholder|lorem|TODO|FIXME|HACK|stub|simulat|hardcoded|sampleData|MOCK_)" 60; } | blk
echo "Total de arquivos com marcadores de mock/simulação: $(cnt '(mock|fake|dummy|simulat|stub|sampleData)')" >> "$OUT"

sec "10. Testes, lint e padrões"
{ echo "# arquivos de teste"; find . \( -name '*.test.*' -o -name '*.spec.*' -o -name 'test_*.py' -o -name '*_test.py' -o -path '*/tests/*' -o -path '*/__tests__/*' \) -not -path '*/node_modules/*' -type f | wc -l
  find . \( -name '*.test.*' -o -name '*.spec.*' -o -name 'test_*.py' \) -not -path '*/node_modules/*' -type f | head -30
  echo "--- CI"; find . -maxdepth 3 \( -path './.github/workflows/*' -o -name '.gitlab-ci.yml' \) -type f | head; } | blk

sec "11. Integrações do plano (pré-existentes?)"
for t in "Obsidian|vault|frontmatter|wikilink" "mermaid|canvas|excalidraw|reactflow|xyflow|konva|fabric" "terminal|xterm|pty|subprocess" "dev/|projects_dir|PROJECTS" "notification|toast|snackbar" "widget|dashboard" "voice|speech|whisper|tts|stt|MediaRecorder|getUserMedia" "memory|memória|embedding|vector|chroma|faiss" "event.?bus|EventEmitter|pubsub|publish|subscribe"; do
  echo "- \`$t\` → $(cnt "$t") arquivos" >> "$OUT"
done

sec "12. Pendências manuais (preencher após leitura)"
cat >> "$OUT" <<'EOF'
- [ ] Classificar cada funcionalidade existente: **manter / adaptar / substituir / descartar**
- [ ] Confirmar quais integrações com o Core são reais e quais simuladas
- [ ] Listar contratos (endpoints, mensagens WS, esquemas) efetivamente existentes
- [ ] Executar build, lint e testes e registrar saída (não executado = "não executado")
- [ ] Registrar riscos e incompatibilidades
- [ ] Decidir estrutura de diretórios final (preservar convenções existentes)
EOF

echo "Relatório gerado em: $OUT"

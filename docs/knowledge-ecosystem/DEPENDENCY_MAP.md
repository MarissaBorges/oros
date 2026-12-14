# Mapa de dependências atual e alvo

## Atual confirmado

```mermaid
flowchart LR
  UI[SPA Knowledge/Projects/Research] --> Django[Django views e urls]
  Django --> VB[VaultBridge e Vault]
  Django --> PR[scanner de projetos]
  Django --> RR[Research Runtime]
  RR --> RET[HybridRetriever]
  RR --> Q[Qdrant opcional]
  RR --> VF[Vault e checkpoints Markdown]
  KM[Knowledge Mode] --> SQLITE[SQLite WAL e migrações próprias]
  KM --> VF
```

Referências: `frontend/js/main.js:15-17,42-44`; `backend/urls.py:69-100,127`; `backend/views.py:617-727,1213-1216`; `backend/research_runtime/runtime.py:28-41,110-155`; `backend/app/bootstrap.py:444-462`.

## Alvo obrigatório

```mermaid
flowchart LR
  UI[Desktop SPA] --> API[Contratos de aplicação]
  API --> K[Knowledge]
  API --> S[Study]
  API --> P[Projects]
  API --> R[Research]
  API --> L[Library]
  K & S & P & R & L --> C[Shared Knowledge Core]
  C --> PG[PostgreSQL]
  AI[OROS Intelligence] --> C
  AI --> V[pgvector + busca lexical]
  V --> PG
  K & L --> FS[Filesystem e vault: originais]
```

Dependências de entrega: `F0 → F1 → F2 → F3 → F4 → F5 → F6 → F7`. F2 pode reutilizar parsing e UI de grafo; F3 pode operar sem F5/F6. O grafo atual representa wikilinks e não substitui o registro de relações. O front-end usa apenas APIs de aplicação.

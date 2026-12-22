# OROS Events Cinematic — Phase G5.1 Specification
## Spector Opportunity Intelligence V2 — Radar Genesis

- **Status:** A CONFIRMAR (implementado e validado tecnicamente; homologação visual pendente)
- **Referência oficial:** `OROS_DESIGN_SPEC/OROS_Spector_Opportunity_V2.html` (intacto)
- **Módulo registrado:** `spector_prospecting` (13º módulo cinematográfico do `CINEMATIC_MODULE_IDS`)

## 1. Matriz de origem dos indicadores

| Indicador | Fonte real persistida | Observações |
| --- | --- | --- |
| Abordagens de alto score pendentes | `spector_outreach_draft` (`sent_at IS NULL`, `approval_status IN ('draft','pending')`) cruzado com `spector_opportunity_dossier` (`MAX(opportunity_score)`) e `spector_send_approval` (exclui `consumed`/`revoked`) | Fila acumulada atual; usa `min_opportunity_score` da config do módulo ou default `50.0` do Spector (`spector_default`). |
| Última prospecção | `spector_investigation_session` (`ORDER BY updated_at DESC`) | Distingue `latest_attempt` de `latest_completed` (`status IN ('completed','ok','done','partial')`). Falha recente não zera resultados anteriores. |
| Empresas coletadas | `metrics_json.discovered_count` / `candidates_count` ou `COUNT(DISTINCT company_id)` em `spector_opportunity_dossier` | Sem duplicação; distinto de `evaluated_companies`. |
| Cobertura geográfica | `spector_investigation_session.city`, `state`, `metrics_json.{lat,lng,radius_km}` | Sem coordenadas reais: `has_geometry: false`, `map_note: "Mapa esquemático · sem coordenadas reais"`. |
| Objetivos comerciais | `spector_opportunity_dossier.commercial_strategy_json.qualified_opportunities` | Deduplicado por `company_id` em cada categoria; categorias podem se sobrepor (`unit: "unique_companies_per_category"`). |
| Narração (4 etapas) | `build_spector_narration()` | 100% determinística (zero LLM), sincronizada com os 4 estágios de Radar Genesis (`spector_01`..`spector_04`). |

## 2. Contrato do payload `spector_prospecting` (briefing read-only)

- `demo` (`false`), `read_only` (`true`), `availability` (`available|partial|empty|failed|processing|unavailable`)
- `completeness`, `partial_failures`, `operator_name`, `timezone`, `updated_at`
- `region`, `coverage`, `geography` (`city`, `state`, `region`, `coordinates`, `radius_km`, `has_geometry`, `map_note`)
- `collected`, `evaluated_companies`, `lastSearch`, `latest_attempt`, `latest_completed`
- `categories[]` (`key`, `name`, `count`, `unit`) e `categories_meta` (`unit`, `overlapping: true`, `evaluated_companies`)
- `pendingHighScore`, `pending_total`, `score_threshold`, `score_threshold_source`
- `narration[]` (4 segmentos `spector_01`..`spector_04`)

## 3. Segurança e controle de custos

- O briefing **nunca** executa descoberta, Google Places, enriquecimento, LLM, geração de rascunhos, aprovação ou envio.
- Execuções autônomas explícitas continuam funcionando apenas quando `module.config.execute_live == true` ou `spector_prospecting_runner` é injetado (ex.: gatilhos agendados e testes S9).
- Execução individual via botão flutuante **Eventos** abre apenas o briefing read-only sem blackout de monitor.

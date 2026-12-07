# Guia de Configuração de API (Perfil B — Híbrido)

> Referências: [PROFILES_CONFIG.md](PROFILES_CONFIG.md) · [backend/infrastructure/models/openai_provider.py](../../backend/infrastructure/models/openai_provider.py) · [backend/infrastructure/models/consumption.py](../../backend/infrastructure/models/consumption.py)

---

## 1. Credenciais Seguras
Nunca coloque chaves de API em arquivos YAML, JSON ou código versionado. O `VoiceConfig` valida e rejeita padrões literais (`sk-...`, `AIza...`, `Bearer ...`).

Exporte a variável de ambiente no processo/serviço:
```bash
export OPENAI_API_KEY="sua-chave-aqui"
```

## 2. Configuração do Perfil Híbrido
```yaml
system:
  operation_mode: hybrid
  offline_mode: hybrid

voice:
  profile: hybrid
  asr:
    provider: local
    model: auto
  tts:
    provider: local
    voice: piper:pt_BR-cadu-medium
  llm:
    provider: api
    api_model: gpt-4o-mini
    api_key_env: OPENAI_API_KEY
    fallback: local          # local | llama_cpp | none
    timeout_seconds: 25.0
```

## 3. Orçamento, Concorrência e Fallback Explícito
- **GPU livre:** Chamadas de streaming para `openai` não adquirem o lease local do `InferenceManager`, liberando a GPU da máquina.
- **Orçamento mensal:** `ConsumptionManager` reserva antes da chamada e liquida os tokens ao concluir ou cancelar (`models.cloud_monthly_budget_usd`, padrão US$ 10.00/mês).
- **Fallback explícito:** Em falha de rede, timeout ou orçamento esgotado (com `fallback != none`), o `VoiceProfileManager` registra `voice.provider_fallback` e `voice.profile_changed`, alterna para o LLM local preservando o histórico da conversa e nunca faz troca silenciosa.

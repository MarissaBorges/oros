# Registro de Limitações e Pendências — O.R.O.S. Voice Runtime

Este documento separa explicitamente o que já está implementado e validado em código/offline do que depende de hardware físico, rede, credenciais ou validação externa do operador.

---

## 1. Pendências Externas e de Hardware (Não comprovadas por mocks/simulação)

| ID / Item | Descrição | Por que ainda está aberto | Como concluir no host |
|---|---|---|---|
| **OROS-F27 (`E2-09` / `E2-10` real)** | Acurácia WER/CER, taxa de falsa correção e decisão final #5 com **voz humana real em microfone físico** (`base` vs `small`) | O corpus autorizado de gravações do operador não existe no repositório e o sandbox isola dispositivos/dados pessoais | Gravar frases autorizadas + rodar `HF_HUB_OFFLINE=1 .venv/bin/python tests/benchmarks/benchmark_whisper_f27.py --manifest <caminho>` ou `tests/benchmarks/benchmark_voice_level2.py --human-manifest <caminho>` |
| **Áudio Full Duplex Real (PipeWire)** | `pw-record` + `pw-play`, ganho real do microfone, sala real e módulo `module-echo-cancel` do PipeWire | Hardware de áudio físico não é exercitado em testes automatizados dentro do sandbox | Executar `OROS_ALLOW_LIVE_MIC_TEST=1 .venv/bin/python scripts/voice-interactive-test.py --confirm-live-mic` com fone/alto-falante reais ([INTERACTIVE_SESSION_GUIDE.md](INTERACTIVE_SESSION_GUIDE.md), [AUDIO_DIAGNOSTICS_GUIDE.md](AUDIO_DIAGNOSTICS_GUIDE.md)) |
| **LLM Live (Ollama CUDA `sm_75` & OpenAI API)** | TTFT e throughput reais com modelos locais no Ollama/llama.cpp (`4 GB` VRAM) e streaming real da API OpenAI com `OPENAI_API_KEY` | Sem acesso ao daemon Ollama em execução nem rede/chaves externas no sandbox | Rodar sessão real com Ollama ativo no perfil `local` ou `OPENAI_API_KEY` exportada no perfil `hybrid` ([OFFLINE_EXECUTION_GUIDE.md](OFFLINE_EXECUTION_GUIDE.md), [API_CONFIGURATION_GUIDE.md](API_CONFIGURATION_GUIDE.md)) |
| **UI Live em Navegador** | Teste manual interativo na Câmara Neural (`#rt-voice-hud`) com SSE em tempo real via servidor Django live | Testes F09 validaram endpoints/SSE via Django `Client` e presença estrutural no HTML/CSS/JS | Subir `.venv/bin/python backend/manage.py runserver` e testar fluxo contínuo completo no navegador |
| **SPECTOR-VAL-01 (Fora do escopo de voz)** | Validação externa do módulo comercial Spector com fontes públicas/WhatsApp/navegador real | Preservada como `blocked` na fila de tarefas | Ver `docs/spector/OPERATIONS.md` |

---

## 2. Limitações Técnicas Conhecidas na Infraestrutura Atual

1. **Dependências CUDA do CTranslate2 (`libcublas.so.12`)**: Conforme medido na Fase F02 ([MODEL_BENCHMARK_F02.md](MODEL_BENCHMARK_F02.md)), o host não possui `libcublas.so.12` nem `torch` instalados; portanto o `FasterWhisperEngine` executa hoje em `cpu` com quantização `int8` (~`1.0–1.4 s` por janela parcial/final no `small`), deixando ~`3673 MiB` livres na GTX 1650 para o LLM local. Caso CUDA 12/cuBLAS seja instalado no futuro ([MODEL_INSTALLATION_GUIDE.md](MODEL_INSTALLATION_GUIDE.md)), reavaliar o orçamento conjunto de VRAM (`<= 3100 MiB` recomendados).
2. **Modelos não instalados localmente (`en_US` Piper, `Kokoro`, `Qwen3-ASR`)**: Apenas as 3 vozes Piper PT-BR (`pt_BR-cadu-medium`, `pt_BR-faber-medium`, `pt_BR-jeff-medium`) estão em `data/voices/`; não há voz `en_US` Piper local nem runtimes `kokoro`/`qwen-asr` instalados. Síntese em inglês offline cai para proxy/fallback até instalação da voz EN conforme guia.
3. **ASR por janelas (`WindowedStreamingAsrEngine`)**: O `faster-whisper` realiza decodificação por janela incremental (`StreamingMode.WINDOWED_INCREMENTAL`) com mesclagem/deduplicação em `IncrementalTextMerger`, e não streaming nativo sub-frame. Em palavras muito curtas de alta velocidade sob janela inicial (ex.: `"Pare agora."`), o decodificador pode retornar transcrições aproximadas (`"Pai agora."`).
4. **AEC em software (NLMS mono linear)**: O `SoftwareEchoCanceller` implementado opera em 16 kHz com filtro adaptativo linear NLMS e guarda textual residual (`ResidualTextEchoGuard`); acústicas altamente não-lineares ou saturação severa de alto-falante ainda se beneficiam de `module-echo-cancel` nativo do PipeWire ou uso de fones de ouvido.
5. **Teste legado fora do sandbox**: `tests/test_api.py::test_vault_notes_endpoint` depende de `/home/borges/minha-mente` fora do diretório do workspace e é explicitamente deselecionado em execuções dentro do sandbox.

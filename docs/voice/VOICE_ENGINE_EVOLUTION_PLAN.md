# Plano técnico: evolução do fluxo de conversação por voz

**Data:** 2026-12-10

**Destinatário:** Claude Code

**Objetivo:** reduzir o tempo entre o último quadro de fala do usuário e o início da reprodução da resposta, preservando qualidade de transcrição, naturalidade e interrupção.

## 1. Estado atual e limites da hipótese

O fluxo de voz contínua já usa captura em quadros, VAD, ASR parcial, LLM em streaming, segmentação de texto, TTS incremental e reprodução contínua. O barge-in já cancela o turno e limpa a fila por `generation_id`. A transcrição **final** ainda é necessária para iniciar a resposta, enquanto hipóteses parciais apenas preparam contexto. A primeira síntese pode ocorrer antes do fim da geração do LLM.

Pontos concretos:

- `backend/speech/realtime/session.py`: captura, VAD, transição de turno, ASR final, resposta e barge-in.
- `backend/speech/realtime/streaming_vad.py`: detecção por RMS/ZCR; `end_of_turn_silence_ms` padrão de 650 ms em `backend/config/schema.py`.
- `backend/speech/realtime/streaming_asr.py`: janelas parciais e transcrição final Faster-Whisper.
- `backend/speech/realtime/turn_manager.py`: contexto, roteamento e streaming do LLM; parcial não executa ações.
- `backend/speech/realtime/text_chunker.py` e `tts_pipeline.py`: limites atuais de 28 a 180 caracteres, fila e síntese sobreposta.
- `backend/speech/realtime/playback.py`: escrita PCM para `pw-play`, `paplay` ou `aplay`.
- `backend/observability/metrics/collector.py`: estatísticas agregadas por estágio, sem cronologia correlacionada por turno.
- `backend/views.py` e `frontend/js/realtime-voice.js`: status e eventos SSE para a interface.

O relatório `docs/voice/E2E_VALIDATION_REPORT.md` registra ASR/TTS reais, mas LLM e dispositivos de áudio simulados. Esses números não constituem uma medição da latência percebida em produção. Verificar primeiro o caminho realmente usado pelo operador: sessão contínua ou os endpoints separados `/api/voice/transcribe`, `/api/chat/stream` e `/api/voice/speak`. Os dois caminhos precisam de cronologias distintas se ambos forem usados.

### Baseline preliminar (antes de mudar o código)

Coletar o que já existe em `GET /api/voice/realtime/status`: contagem, mediana e p95 de ASR, TTFT do LLM e primeiro PCM do TTS, com perfil, modelos e hardware registrados. Medir ao menos uma sessão real e anotar pausas naturais, respostas cortadas, barge-in e qualidade PT-BR. Rotular este conjunto como **baseline parcial**: as métricas não estão correlacionadas por turno e não medem o início audível. Após a instrumentação abaixo, coletar a **baseline definitiva** no mesmo cenário, antes de modificar VAD, ASR ou TTS.

## 2. Contrato de medição por turno — implementar primeiro

Criar uma estrutura de telemetria por `(session_id, turn_id, generation_id)` com `time.perf_counter_ns()` e retenção limitada em memória. Registrar tempos absolutos somente dentro do processo; publicar **durações**, não timestamps monotônicos brutos, na API. O mesmo relógio deve medir todos os estágios da sessão. Excluir da amostra de sucesso turnos cancelados, vazios, com fallback ou erro, mas contá-los separadamente.

| Marco | Ponto de captura | Definição |
|---|---|---|
| `speech_started` | VAD em `session.py` | Primeiro quadro aceito como fala |
| `speech_last_frame` | VAD em `streaming_vad.py` | Último quadro classificado como fala antes do silêncio final; passar seu timestamp ao chamador, sem inferir `vad_endpoint - 650 ms` |
| `vad_endpoint` | `speech_ended` em `session.py` | Turno encerrado |
| `asr_final` | Saída de `end_turn()` | Transcrição final disponível para o turno |
| `llm_request_start` | Antes de `stream_infer()` | Início efetivo da chamada ao modelo |
| `llm_first_text` | Primeiro `chunk.delta` não vazio | Primeiro texto utilizável, inclusive respostas determinísticas |
| `tts_first_segment_submitted` | `submit_segment()` | Primeiro trecho aceito na fila |
| `tts_first_pcm_ready` | Primeiro chunk da síntese | PCM gerado, antes da fila de reprodução |
| `playback_first_write` | `ContinuousAudioPlayback._writer_loop()` | Primeiro PCM escrito no processo de áudio; **proxy de reprodução**, não prova de som audível |
| `turn_end` | Finalização ou cancelamento | Permite medir geração total, falhas e interrupções |

Calcular: `endpoint_ms`, `asr_final_ms`, `handoff_ms`, `llm_ttft_ms`, `text_to_tts_submit_ms`, `tts_queue_and_synthesis_ms`, `playback_queue_ms` e `last_speech_to_playback_write_ms`. Não somar métricas agregadas de turnos diferentes. Adicionar p50/p95 por perfil, provedor, modelo ASR/LLM, voz, dispositivo e resultado. Manter o endpoint atual compatível; adicionar uma visão limitada de turnos recentes ou um endpoint diagnóstico próprio. Não expor transcrição nem áudio na telemetria por padrão.

Observação: áudio **audível** requer teste externo com loopback ou microfone de referência. Nomear a métrica interna `playback_first_write`, nunca `audible_start`.

Para validar áudio audível, usar loopback do dispositivo de saída ou captura física sincronizada e registrar o atraso entre `playback_first_write` e o primeiro sinal reproduzido acima de um limiar calibrado. Relatar separadamente o proxy interno e essa medição externa, com dispositivo, driver e tamanho de buffer. Não combinar relógios de processos ou máquinas sem sincronização explícita.

**Arquivos prováveis:** `contracts/voice.py`, `contracts/events.py`, `session.py`, `streaming_vad.py`, `turn_manager.py`, `tts_pipeline.py`, `playback.py`, `collector.py`, `manager.py`, `views.py`, `urls.py`. Usar o contrato de eventos existente; acrescentar tipos apenas onde o novo marco for útil fora do processo.

**Aceite:** uma conversa simulada produz cronologia ordenada e intervalos não negativos; um turno cancelado não contamina p50/p95 de sucesso; a API retorna amostras correlacionadas e agregados; ausência de texto/PCM sensível no diagnóstico; o teste com reprodução simulada é identificado como proxy.

## 3. Contratos intercambiáveis de providers

O OROS já possui `StreamingAsrProtocol` e `IncrementalTtsProtocol` em `backend/speech/realtime/protocols.py`, e `ModelProvider`/`StreamingModelProvider` em `backend/infrastructure/models/provider.py`. `VoiceRuntimeManager` já usa fábricas injetáveis. Reutilizar esses limites em vez de criar uma hierarquia paralela chamada `ASRProvider → VADProvider → LLMProvider → TTSProvider`. O fluxo de dados real é **captura → VAD → ASR → LLM → TTS → reprodução**; os providers são substituíveis em cada estágio, não encadeados como herança.

O VAD atual (`StreamingVad`) é uma classe concreta. Introduzir um protocolo mínimo de VAD somente quando houver uma segunda implementação ou um teste A/B que o exija. Padronizar identificação de provider, versão/modelo, capacidades, parâmetros, eventos de cancelamento e telemetria por turno no nível de composição. Testes de contrato devem exercitar cada implementação com os mesmos casos: quadros parciais/finais, pausa, cancelamento, erro e liberação de recursos. A seleção de provider deve ser configurável e reversível, mantendo Faster-Whisper como padrão/fallback durante o experimento Nemotron.

## 4. Endpointing: experimento controlado

Depois da linha de base, comparar `650`, `400`, `300` e `200 ms`, com 400 ms como candidato inicial, **sem alterar o padrão antes dos testes**. Medir também divisões indevidas de frase, respostas iniciadas enquanto o usuário ainda fala e taxa de correção/barge-in. Avaliar endpointing adaptativo usando pausa, energia e estabilidade das hipóteses ASR; manter um limite máximo de silêncio. O campo `short_pause_tolerance_ms` existe na configuração, mas verificar se participa da decisão real antes de depender dele.

**Arquivos:** `backend/config/schema.py`, `streaming_vad.py`, `session.py` e testes de VAD.

**Aceite:** redução demonstrada do p50/p95 entre último quadro de fala e endpoint, sem regressão relevante nas pausas naturais e frases longas do corpus PT-BR do operador.

## 5. ASR: otimização atual e prova de conceito Nemotron

Primeiro medir custo de janelas parciais, transcrição final, carregamento do modelo e competição de CPU/GPU com o LLM. As parciais atuais reprocessam janelas acumuladas; verificar se o trabalho final pode reaproveitar estado ou se a troca de mecanismo é necessária. Preservar o contrato `StreamingAsrProtocol`, `AsrEvent` e o Faster-Whisper como opção de produção.

Implementar o **Nemotron 3.5 ASR Streaming 0.6B** como adaptador experimental atrás do mesmo protocolo, sem criar outro gerenciador de sessão. A documentação oficial descreve modelo cache-aware FastConformer-RNNT, streaming incremental e suporte a `pt-BR`. Escolher runtime local após prova curta de compatibilidade, memória e instalação no hardware-alvo; o exemplo de transcrição de arquivo não comprova integração incremental. Suportar inicialização, `push_frame`, `end_turn`, cancelamento, descarregamento e métricas de primeira hipótese/final. Desativar por padrão até passar pelo gate.

Comparar ambos com as **mesmas gravações autorizadas**: WER/CER PT-BR, termos técnicos e nomes de arquivos, latência da primeira parcial, estabilidade das hipóteses, final após endpoint, RAM/VRAM e impacto simultâneo no LLM. Se faltar corpus humano, registrar a limitação e usar áudio sintético só como ensaio técnico. Selecionar Nemotron apenas se melhorar a métrica principal com qualidade aceitável.

**Arquivos:** novo adaptador sob `backend/speech/`, fábrica em `backend/speech/realtime/manager.py`, configuração em `backend/config/schema.py`; reutilizar testes de `tests/speech/test_streaming_asr_f03.py` e benchmarks de voz.

## 6. Handoff LLM, TTS e playback

Instrumentar espera entre `asr_final` e `llm_request_start`, incluindo acesso a histórico, roteamento, lease de inferência e carregamento. Avaliar pré-aquecimento e preparação de contexto durante ASR parcial **sem executar ferramentas, persistir como fala confirmada ou disparar TTS**. Resposta continua a depender da transcrição final. Medir TTFT e duração total por provedor/modelo; tratar respostas determinísticas separadamente das inferências.

Testar tamanhos do primeiro trecho TTS e limites subsequentes sobre `IncrementalTextChunker`, preservando fronteiras naturais e prosódia. Medir `llm_first_text → tts_first_segment_submitted → tts_first_pcm_ready → playback_first_write`. O Piper atual gera PCM de um segmento antes de subdividi-lo em chunks; validar se essa etapa, o carregamento da voz ou a fila domina o início da fala. Não substituir o mecanismo TTS antes dessa medição.

**Arquivos:** `turn_manager.py`, `inference_runtime.py`, `text_chunker.py`, `tts_engine.py`, `tts_pipeline.py`, `playback.py`.

**Aceite:** primeira resposta audível mais cedo no ensaio com dispositivo real, sem cortes, repetição, piora perceptível da fala ou violação da ordem dos segmentos.

## 7. Conversação e regressão

O barge-in, o cancelamento e os estados `LISTENING`, `RECOGNIZING`, `THINKING`, `SPEAKING` e `INTERRUPTED` já existem. Consolidar suas transições a partir dos eventos reais. Em especial, `SPEAKING` hoje é acionado no primeiro texto do LLM, antes de haver áudio reproduzido; ajustar para o marco de reprodução, com estado intermediário apropriado. Medir tempo de barge-in até a parada da escrita de áudio e garantir que `generation_id` bloqueie chunks antigos. Backchannels e mudanças de prosódia são experimentos posteriores, sujeitos a avaliação de interrupções falsas e naturalidade.

Executar regressões de VAD, ASR, streaming de LLM, TTS incremental, full duplex, API/SSE e E2E (`tests/speech/` e `tests/integration/test_voice_e2e_f10.py`). Acrescentar testes de cronologia e cancelamento que verifiquem comportamento, sem espelhar a implementação. Validar em sessão com microfone e saída PipeWire reais, modelo local real e ao menos 30 turnos representativos por perfil; registrar p50/p95, configuração e hardware. Metas de 500–800 ms são **hipóteses de produto**, não critério de aprovação antes da linha de base.

## Ordem de entrega e gates

1. **Baseline preliminar:** observar o fluxo atual com métricas existentes e sessões reais; documentar o que elas não conseguem medir.
2. **Instrumentação:** correlacionar eventos por turno, separar PCM gerado, escrito e audível; recolher a baseline definitiva antes de otimizar.
3. **VAD:** comparar um tempo de encerramento por experimento, com as demais variáveis congeladas e teste de pausas naturais.
4. **Nemotron:** integrar atrás de `StreamingAsrProtocol`, com Faster-Whisper disponível como fallback; comparar qualidade e latência nas mesmas gravações.
5. **Otimização:** investigar handoff LLM, segmentação TTS, buffers e reprodução, alterando um fator por vez.
6. **Regressão:** validar barge-in, cancelamento, concorrência, ordem dos chunks, naturalidade e transcrição PT-BR em todas as fases; repetir a bateria completa no fechamento.

Não aceitar redução de latência acompanhada de perda perceptível de qualidade de transcrição. Não mudar ASR, VAD e TTS ao mesmo tempo em benchmarks comparativos. Cada entrega deve trazer: inspeção do componente existente antes da edição, diff pequeno, configuração reversível, resultados antes/depois no **mesmo** conjunto de turnos, regressões relevantes e limitações explícitas. Uma fase só termina após evidência dos testes e, quando aplicável, medição no hardware real. Não trocar o provedor padrão por estimativa ou benchmark de outro hardware.

## Fonte externa para o experimento ASR

- [NVIDIA: ficha do Nemotron 3.5 ASR Streaming 0.6B](https://huggingface.co/nvidia/nemotron-3.5-asr-streaming-0.6b): arquitetura, streaming, exemplo de uso e idiomas, incluindo `pt-BR`.
- [NVIDIA: ficha do NIM Nemotron ASR Streaming](https://build.nvidia.com/nvidia/nemotron-asr-streaming/modelcard): perfis e condições de distribuição.

## Estado de execução em 2026-12-10

A instrumentação inicial da sessão contínua foi implementada em `backend/speech/realtime/turn_timeline.py` e conectada a captura, VAD, ASR, primeiro texto, TTS e reprodução. `GET /api/voice/realtime/status` agora inclui `metrics.turn_timeline`, com marcos relativos por `(session_id, turn_id, generation_id)`, intervalos e p50/p95 apenas de turnos concluídos. O buffer conserva no máximo 200 turnos e não armazena texto nem áudio. O marco `playback_first_write` significa escrita de PCM no player; em testes simulados significa aceitação do chunk pelo player simulado. O quadro capturado pelo dispositivo real traz timestamp monotônico; quadros injetados sem esse campo usam o instante de processamento.

**Verificação:** 46 testes de `tests/speech/` passaram quando excluídas duas falhas independentes: um teste de HUD legado que procura elementos ausentes no `frontend/index.html` atual e um teste de transcrição concorrente que também falha isoladamente. O novo teste integrado com ASR/TTS simulados percorreu até o primeiro chunk de playback e confirmou a cronologia e a API. O cenário F10 com ASR/TTS reais não completou dentro de 12 s neste ambiente: permaneceu em `RECOGNIZING`, com 3 parciais, 0 finais e apenas 96 quadros processados; a transcrição parcial demorou cerca de 2,1 s. Isso não demonstra latência do OROS em hardware real nem regressão causada pelo rastreador. Baseline real, validação audível por loopback, otimização de VAD e Nemotron permanecem pendentes.

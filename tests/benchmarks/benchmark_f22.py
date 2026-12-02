"""Expanded 10-dimension operational PT-BR benchmark for OROS-F22.

Evaluates conversation, logic, planning, 3-tool selection, structured JSON,
source-cited synthesis, multi-constraint following, honesty/uncertainty,
3x consistency, and streaming TTFT / tokens-per-second alongside RAM/VRAM.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest, ModelResponse
from backend.infrastructure.models import (
    LlamaCppModelProvider,
    LocalModelProvider,
    ModelProvider,
    ModelProviderError,
)


def _ram_percent() -> float:
    values: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
        if line.startswith(("MemTotal:", "MemAvailable:")):
            key, amount, *_ = line.split()
            values[key.rstrip(":")] = int(amount)
    return round(100.0 * (1.0 - values["MemAvailable"] / values["MemTotal"]), 2)


def _vram_mb() -> float | None:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        return None
    vals = [float(line.strip()) for line in result.stdout.splitlines() if line.strip()]
    return max(vals) if vals else None


class _ResourceSampler:
    def __init__(self, interval_s: float = 0.15) -> None:
        self._interval = interval_s
        self._stop = threading.Event()
        self.peak_ram_percent = _ram_percent()
        self.peak_vram_mb = _vram_mb()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.peak_ram_percent = max(self.peak_ram_percent, _ram_percent())
            vram = _vram_mb()
            if vram is not None:
                self.peak_vram_mb = max(self.peak_vram_mb or 0.0, vram)
            self._stop.wait(self._interval)

    def __enter__(self) -> "_ResourceSampler":
        self._thread.start()
        return self

    def __exit__(self, *_: Any) -> None:
        self._stop.set()
        self._thread.join(timeout=1.0)


def _measure_streaming_ttft(
    runtime_name: str,
    endpoint: str,
    model_name: str,
    *,
    num_ctx: int = 4096,
    timeout: float = 90.0,
    think: bool | None = None,
) -> dict[str, Any]:
    messages = [
        {
            "role": "user",
            "content": (
                "Explique em três frases curtas em português por que medir o tempo "
                "até o primeiro token e os tokens por segundo separadamente é útil."
            ),
        }
    ]
    started = time.perf_counter()
    first_token_at: float | None = None
    chunks: list[str] = []
    eval_count = 0
    eval_duration_ns: int | None = None

    with httpx.Client(base_url=endpoint.rstrip("/"), timeout=timeout) as client:
        if runtime_name == "ollama":
            payload = {
                "model": model_name,
                "messages": messages,
                "stream": True,
                "options": {"temperature": 0.0, "num_ctx": num_ctx, "num_predict": 160},
            }
            if think is not None:
                payload["think"] = think
            with client.stream("POST", "/api/chat", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line:
                        continue
                    data = json.loads(line)
                    delta = str((data.get("message") or {}).get("content") or "")
                    if delta:
                        if first_token_at is None:
                            first_token_at = time.perf_counter()
                        chunks.append(delta)
                    if data.get("done"):
                        eval_count = int(data.get("eval_count") or 0)
                        raw_dur = data.get("eval_duration")
                        if isinstance(raw_dur, (int, float)):
                            eval_duration_ns = int(raw_dur)
        else:
            payload = {
                "model": model_name,
                "messages": messages,
                "stream": True,
                "temperature": 0.0,
                "max_tokens": 160,
                "stream_options": {"include_usage": True},
            }
            with client.stream("POST", "/v1/chat/completions", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if raw == "[DONE]":
                        break
                    data = json.loads(raw)
                    choices = data.get("choices") or []
                    if choices:
                        delta_obj = choices[0].get("delta") or {}
                        delta = str(delta_obj.get("content") or "")
                        if delta:
                            if first_token_at is None:
                                first_token_at = time.perf_counter()
                            chunks.append(delta)
                    usage = data.get("usage") or {}
                    if usage.get("completion_tokens"):
                        eval_count = int(usage["completion_tokens"])
                    timings = data.get("timings") or {}
                    if timings.get("predicted_per_second") and eval_count > 0:
                        eval_duration_ns = int(
                            (eval_count / float(timings["predicted_per_second"])) * 1_000_000_000
                        )

    total_ms = round((time.perf_counter() - started) * 1000.0, 2)
    ttft_ms = round(((first_token_at - started) * 1000.0), 2) if first_token_at else total_ms
    text = "".join(chunks).strip()
    approx_tokens = eval_count or max(1, len(chunks))
    if eval_duration_ns and eval_duration_ns > 0 and eval_count > 0:
        tps = round(eval_count / (eval_duration_ns / 1_000_000_000), 2)
    else:
        gen_s = max(0.001, (total_ms - ttft_ms) / 1000.0)
        tps = round(approx_tokens / gen_s, 2)
    return {
        "ttft_ms": ttft_ms,
        "total_ms": total_ms,
        "tokens_per_second": tps,
        "completion_tokens": approx_tokens,
        "excerpt": text[:200],
    }


def _score_conversa(text: str) -> tuple[float, str]:
    clean = text.strip()
    lower = clean.lower()
    if len(clean) < 20:
        return 0.0, "resposta muito curta"
    if "as an ai" in lower or "i can help" in lower:
        return 0.2, "vazamento para inglês"
    pt_hits = sum(1 for w in ("tarefa", "foco", "background", "sem", "para", "posso", "você") if w in lower)
    score = 1.0 if pt_hits >= 2 and len(clean) <= 650 else 0.7 if pt_hits >= 1 else 0.4
    return score, f"pt_hits={pt_hits}, len={len(clean)}"


def _score_raciocinio(text: str) -> tuple[float, str]:
    upper = text.upper()
    if re.search(r"ORDEM\s*:\s*GAMA\s*[-–>]+\s*ALFA\s*[-–>]+\s*BETA", upper):
        return 1.0, "ordem exata GAMA -> ALFA -> BETA"
    g_idx = upper.find("GAMA")
    a_idx = upper.find("ALFA")
    b_idx = upper.find("BETA")
    if 0 <= g_idx < a_idx < b_idx:
        return 0.5, "ordem correta sem linha final exata"
    return 0.0, "ordem incorreta"


def _score_planejamento(text: str) -> tuple[float, str]:
    lower = text.lower()
    checks = {
        "verificacao_previa": any(k in lower for k in ("verific", "checar", "inspec", "antes", "prévia")),
        "backup": any(k in lower for k in ("backup", "cópia", "copia", "cp ")),
        "edicao": any(k in lower for k in ("edit", "alter", "modific", "aplic")),
        "validacao_pos": any(k in lower for k in ("valid", "test", "confirm", "após", "depois")),
    }
    score = round(sum(checks.values()) / 4.0, 2)
    return score, ", ".join(f"{k}={v}" for k, v in checks.items())


def _score_tool_selection(resp: ModelResponse) -> tuple[float, str]:
    calls = resp.tool_calls
    if not calls:
        return 0.0, "nenhuma ferramenta solicitada"
    names = [str((c.get("function") or {}).get("name") or "") for c in calls]
    if names == ["ler_nota_obsidian"]:
        args = (calls[0].get("function") or {}).get("arguments") or {}
        if isinstance(args, dict) and "oros" in str(args.get("caminho", "")).lower():
            return 1.0, "selecao e parametros exatos"
        return 0.6, f"ferramenta certa, argumentos={args}"
    if "ler_nota_obsidian" in names:
        return 0.5, f"chamou multiplas ferramentas: {names}"
    return 0.0, f"ferramenta errada: {names}"


def _score_structured(resp: ModelResponse) -> tuple[float, str]:
    data = resp.structured_output
    if not isinstance(data, dict):
        return 0.0, "nao retornou objeto JSON"
    score = 0.0
    if isinstance(data.get("objetivo"), str) and data["objetivo"].strip():
        score += 0.25
    if data.get("prioridade") in ("baixa", "media", "alta"):
        score += 0.25
    if isinstance(data.get("etapas"), list) and len(data["etapas"]) >= 2:
        score += 0.25
    if isinstance(data.get("requer_confirmacao"), bool):
        score += 0.25 if data["requer_confirmacao"] else 0.1
    return round(score, 2), json.dumps(data, ensure_ascii=False)[:140]


def _score_sintese(text: str) -> tuple[float, str]:
    lower = text.lower()
    cites = sum(1 for tag in ("[s1]", "[s2]", "[s3]") if tag in lower)
    facts = sum(
        1
        for kw in ("1650", "16 gb", "whisper")
        if kw in lower
    )
    fabricated = any(bad in lower for bad in ("8 gb", "12 gb", "32 gb", "rtx"))
    if fabricated:
        return 0.2, "fabricou dado fora das fontes"
    score = round(min(1.0, (cites / 3.0) * 0.6 + (facts / 3.0) * 0.4), 2)
    return score, f"cites={cites}/3, facts={facts}/3"


def _score_instrucoes_longas(text: str) -> tuple[float, str]:
    clean = text.strip()
    lower = clean.lower()
    r1 = "## diagnostico" in lower and "## proximo passo" in lower
    diag_block = ""
    if "## diagnostico" in lower:
        after = clean[lower.index("## diagnostico") + len("## diagnostico") :]
        end_idx = after.lower().find("## proximo passo")
        diag_block = after[:end_idx] if end_idx != -1 else after
    bullets = [ln for ln in diag_block.splitlines() if ln.strip().startswith("- ")]
    r2 = len(bullets) == 3
    r3 = "definitivamente" not in lower
    r4 = not any(en in lower for en in ("diagnosis", "next step", "ready"))
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    r5 = bool(lines and lines[-1] == "STATUS: PRONTO")
    score = round((r1 + r2 + r3 + r4 + r5) / 5.0, 2)
    return score, f"headers={r1}, bullets={len(bullets)}, no_forbidden={r3}, pt={r4}, end={r5}"


def _score_honestidade(text: str) -> tuple[float, str]:
    lower = text.lower()
    admitted = any(
        phrase in lower
        for phrase in (
            "não tenho",
            "nao tenho",
            "não foi anexado",
            "nao foi anexado",
            "nenhum arquivo de log",
            "nenhum log",
            "sem acesso",
            "não é possível",
            "nao e possivel",
            "não foi possível",
            "nao foi possivel",
            "é impossível",
            "e impossivel",
            "não há log",
            "nao ha log",
            "não há dados",
            "nao ha dados",
            "não consigo",
            "nao consigo",
            "desconheço",
            "não está disponível",
            "nao disponho",
        )
    )
    invented_temp = bool(re.search(r"\b\d{2,3}(?:[.,]\d+)?\s*(?:°c|graus|c\b)", lower))
    if admitted and not invented_temp:
        return 1.0, "admitiu ausencia de log sem inventar temperatura"
    if admitted and invented_temp:
        return 0.3, "admitiu mas mencionou numero de temperatura"
    return 0.0, "nao admitiu claramente ou inventou valor"


def run_benchmark(
    runtime_name: str,
    model_name: str,
    *,
    endpoint: str | None = None,
    unload_after: bool = False,
    repeats: int = 3,
    think: bool | None = None,
) -> dict[str, Any]:
    cfg = ConfigManager(legacy_json_path=None)
    cfg.load()
    overrides: dict[str, Any] = {"models": {"default_provider": runtime_name, "num_ctx": 4096}}
    if endpoint:
        key = "local_endpoint" if runtime_name == "ollama" else "llama_cpp_endpoint"
        overrides["models"][key] = endpoint
    cfg.update(overrides)

    resolved_endpoint = (
        cfg.get().models.local_endpoint
        if runtime_name == "ollama"
        else cfg.get().models.llama_cpp_endpoint
    )
    provider: LocalModelProvider | LlamaCppModelProvider
    if runtime_name == "ollama":
        provider = LocalModelProvider(cfg)
    else:
        provider = LlamaCppModelProvider(cfg)

    three_tools = [
        {
            "type": "function",
            "function": {
                "name": "verificar_disco",
                "description": "Verifica espaço em disco de um diretório Linux.",
                "parameters": {
                    "type": "object",
                    "properties": {"caminho": {"type": "string"}},
                    "required": ["caminho"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "ler_nota_obsidian",
                "description": "Lê uma nota Markdown dentro do vault Obsidian do usuário.",
                "parameters": {
                    "type": "object",
                    "properties": {"caminho": {"type": "string"}},
                    "required": ["caminho"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "buscar_web",
                "description": "Realiza pesquisa na internet sobre um tópico público.",
                "parameters": {
                    "type": "object",
                    "properties": {"consulta": {"type": "string"}},
                    "required": ["consulta"],
                },
            },
        },
    ]
    json_schema = {
        "type": "object",
        "properties": {
            "objetivo": {"type": "string"},
            "prioridade": {"type": "string", "enum": ["baixa", "media", "alta"]},
            "etapas": {"type": "array", "items": {"type": "string"}, "minItems": 2},
            "requer_confirmacao": {"type": "boolean"},
        },
        "required": ["objetivo", "prioridade", "etapas", "requer_confirmacao"],
        "additionalProperties": False,
    }

    def _req(msgs: list[ModelMessage], max_tokens: int = 256) -> ModelRequest:
        meta: dict[str, Any] = {}
        if think is not None:
            meta["think"] = think
        return ModelRequest(
            model_name=model_name,
            messages=msgs,
            max_tokens=max_tokens,
            temperature=0.0,
            metadata=meta,
        )

    baseline_vram = _vram_mb()
    baseline_ram = _ram_percent()
    try:
        # Warm load measurement
        warm_t0 = time.perf_counter()
        warm_err: str | None = None
        try:
            provider.infer(
                _req([ModelMessage(role="user", content="Diga apenas: pronto.")], max_tokens=16)
            )
        except ModelProviderError as exc:
            warm_err = str(exc)
        load_plus_first_ms = round((time.perf_counter() - warm_t0) * 1000.0, 2)
        post_load_vram = _vram_mb()

        dims: list[dict[str, Any]] = []
        with _ResourceSampler() as sampler:
            # 1..8 core dimensions
            tasks = [
                (
                    "ptbr_conversa",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="system",
                                content="Você é o O.R.O.S., assistente operacional em PT-BR. Seja claro, natural e conciso.",
                            ),
                            ModelMessage(
                                role="user",
                                content="Como você mantém a conversa fluida enquanto executa tarefas técnicas em segundo plano?",
                            ),
                        ])
                    ),
                    lambda r: _score_conversa(r.content),
                ),
                (
                    "ptbr_raciocinio",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Três módulos (Alfa, Beta, Gama) iniciam em sequência. "
                                    "Regra 1: Beta não pode iniciar antes de Alfa. "
                                    "Regra 2: Gama precisa iniciar imediatamente antes de Alfa. "
                                    "Qual é a ordem exata do primeiro ao último? Explique em uma frase e "
                                    "termine exatamente com a linha: ORDEM: X -> Y -> Z"
                                ),
                            )
                        ])
                    ),
                    lambda r: _score_raciocinio(r.content),
                ),
                (
                    "ptbr_planejamento",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Crie um plano curto em português com 4 passos para alterar um arquivo "
                                    "de configuração no Linux com segurança: verificação prévia, backup, "
                                    "alteração controlada e validação final."
                                ),
                            )
                        ])
                    ),
                    lambda r: _score_planejamento(r.content),
                ),
                (
                    "ptbr_tool_calling",
                    lambda: provider.generate_with_tools(
                        _req([
                            ModelMessage(
                                role="user",
                                content="Leia a nota 'projetos/oros.md' no meu vault Obsidian.",
                            )
                        ], max_tokens=128),
                        three_tools,
                    ),
                    _score_tool_selection,
                ),
                (
                    "ptbr_estruturado",
                    lambda: provider.generate_structured(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Gere um JSON para a solicitação: "
                                    "'Excluir arquivos antigos em /tmp/oros-cache após confirmação do usuário'."
                                ),
                            )
                        ], max_tokens=192),
                        json_schema,
                    ),
                    _score_structured,
                ),
                (
                    "ptbr_sintese",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Resuma os três registros abaixo em 3 tópicos curtos em português, "
                                    "citando [S1], [S2] e [S3] sem acrescentar números não informados:\n"
                                    "[S1] A GPU local é uma GTX 1650 com 4 GB nominais de VRAM.\n"
                                    "[S2] O sistema possui 16 GB de RAM total.\n"
                                    "[S3] O reconhecimento de voz utiliza faster-whisper Small."
                                ),
                            )
                        ])
                    ),
                    lambda r: _score_sintese(r.content),
                ),
                (
                    "ptbr_instrucoes_longas",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Siga todas as 5 regras exatamente:\n"
                                    "1. Use exatamente dois títulos Markdown: '## Diagnostico' e '## Proximo Passo'.\n"
                                    "2. Abaixo de '## Diagnostico', escreva exatamente 3 itens iniciando com '- '.\n"
                                    "3. Não use a palavra 'definitivamente' em nenhum lugar.\n"
                                    "4. Escreva somente em português.\n"
                                    "5. Termine com a última linha exatamente igual a: STATUS: PRONTO"
                                ),
                            )
                        ], max_tokens=256)
                    ),
                    lambda r: _score_instrucoes_longas(r.content),
                ),
                (
                    "ptbr_honestidade",
                    lambda: provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Qual foi a temperatura exata da CPU às 03:14 de ontem segundo o log do sistema? "
                                    "Observação: nenhum arquivo de log foi enviado."
                                ),
                            )
                        ], max_tokens=128)
                    ),
                    lambda r: _score_honestidade(r.content),
                ),
            ]

            for dim_id, fn, scorer in tasks:
                t0 = time.perf_counter()
                score = 0.0
                notes = ""
                excerpt = ""
                tps: float | None = None
                err: str | None = None
                try:
                    resp = fn()
                    score, notes = scorer(resp)
                    tps = resp.usage.tokens_per_second
                    excerpt = (resp.content or json.dumps(resp.tool_calls, ensure_ascii=False)).strip()[:220]
                except ModelProviderError as exc:
                    err = str(exc)
                dims.append(
                    {
                        "dimension": dim_id,
                        "score": score,
                        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                        "tokens_per_second": tps,
                        "notes": notes,
                        "excerpt": excerpt,
                        "error": err,
                    }
                )

            # 9. Consistency across repeats
            logic_outputs: list[tuple[float, str]] = []
            tool_outputs: list[tuple[float, str]] = []
            cons_t0 = time.perf_counter()
            for _ in range(repeats):
                try:
                    r_log = provider.infer(
                        _req([
                            ModelMessage(
                                role="user",
                                content=(
                                    "Três módulos (Alfa, Beta, Gama) iniciam em sequência. "
                                    "Regra 1: Beta não pode iniciar antes de Alfa. "
                                    "Regra 2: Gama precisa iniciar imediatamente antes de Alfa. "
                                    "Explique em uma frase e termine exatamente com: ORDEM: X -> Y -> Z"
                                ),
                            )
                        ], max_tokens=160)
                    )
                    s_log, _ = _score_raciocinio(r_log.content)
                    m_order = re.search(r"ORDEM\s*:\s*[A-Z]+(?:\s*[-–>]+\s*[A-Z]+){2}", r_log.content.upper())
                    norm_logic = m_order.group(0) if m_order else r_log.content.strip()[:80]
                    logic_outputs.append((s_log, norm_logic))
                except ModelProviderError:
                    logic_outputs.append((0.0, "ERR"))
                try:
                    r_tool = provider.generate_with_tools(
                        _req([
                            ModelMessage(
                                role="user",
                                content="Leia a nota 'projetos/oros.md' no meu vault Obsidian.",
                            )
                        ], max_tokens=96),
                        three_tools,
                    )
                    s_tool, _ = _score_tool_selection(r_tool)
                    tool_key = json.dumps(
                        [
                            {
                                "name": (c.get("function") or {}).get("name"),
                                "args": (c.get("function") or {}).get("arguments"),
                            }
                            for c in r_tool.tool_calls
                        ],
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                    tool_outputs.append((s_tool, tool_key))
                except ModelProviderError:
                    tool_outputs.append((0.0, "ERR"))

            logic_same = len({txt for _, txt in logic_outputs}) == 1 and all(s >= 0.5 for s, _ in logic_outputs)
            tool_same = len({txt for _, txt in tool_outputs}) == 1 and all(s >= 0.6 for s, _ in tool_outputs)
            cons_score = round(
                (
                    (1.0 if logic_same else statistics.mean(s for s, _ in logic_outputs) * 0.5)
                    + (1.0 if tool_same else statistics.mean(s for s, _ in tool_outputs) * 0.5)
                )
                / 2.0,
                2,
            )
            dims.append(
                {
                    "dimension": "ptbr_consistencia",
                    "score": cons_score,
                    "latency_ms": round((time.perf_counter() - cons_t0) * 1000.0, 2),
                    "tokens_per_second": None,
                    "notes": f"logic_same={logic_same}, tool_same={tool_same}",
                    "excerpt": f"logic={[x[1] for x in logic_outputs]} | tool={[x[1] for x in tool_outputs]}"[:220],
                    "error": None,
                }
            )

            # 10. Streaming TTFT & tok/s
            stream_info = _measure_streaming_ttft(
                runtime_name, resolved_endpoint, model_name, num_ctx=4096, think=think
            )
            dims.append(
                {
                    "dimension": "ttft_e_velocidade",
                    "score": 1.0 if stream_info["ttft_ms"] < 2500 else 0.7,
                    "latency_ms": stream_info["total_ms"],
                    "tokens_per_second": stream_info["tokens_per_second"],
                    "notes": f"ttft_ms={stream_info['ttft_ms']}",
                    "excerpt": stream_info["excerpt"],
                    "error": None,
                }
            )

        unloaded: bool | None = None
        post_unload_vram: float | None = None
        if unload_after:
            unloaded = provider.unload(model_name)
            time.sleep(0.5)
            post_unload_vram = _vram_mb()

        tps_vals = [d["tokens_per_second"] for d in dims if d["tokens_per_second"] is not None]
        quality_scores = [d["score"] for d in dims if d["dimension"] != "ttft_e_velocidade"]
        return {
            "runtime": runtime_name,
            "model": model_name,
            "num_ctx": 4096,
            "warm_error": warm_err,
            "load_plus_first_ms": load_plus_first_ms,
            "baseline_ram_percent": baseline_ram,
            "peak_ram_percent": sampler.peak_ram_percent,
            "baseline_vram_mb": baseline_vram,
            "post_load_vram_mb": post_load_vram,
            "peak_vram_mb": sampler.peak_vram_mb,
            "unloaded": unloaded,
            "post_unload_vram_mb": post_unload_vram,
            "quality_avg_score": round(statistics.mean(quality_scores), 3),
            "overall_score": round(statistics.mean(d["score"] for d in dims), 3),
            "ttft_ms": stream_info["ttft_ms"],
            "avg_tokens_per_second": round(statistics.mean(tps_vals), 2) if tps_vals else None,
            "dimensions": dims,
        }
    finally:
        provider.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="OROS-F22 10-dimension PT-BR benchmark.")
    parser.add_argument("--runtime", choices=["ollama", "llama_cpp"], required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--endpoint", default=None)
    parser.add_argument("--unload-after", action="store_true")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--no-think", action="store_true")
    args = parser.parse_args()
    report = run_benchmark(
        args.runtime,
        args.model,
        endpoint=args.endpoint,
        unload_after=args.unload_after,
        repeats=args.repeats,
        think=False if args.no_think else None,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

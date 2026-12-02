"""Live Ollama and llama.cpp E2E tool-calling & ExecutionGateway validation for OROS-F23."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.bootstrap import create_application
from backend.cognition.tool_use import ToolDefinition
from backend.contracts import (
    ModelMessage,
    ModelProfile,
    ModelRequest,
    PermissionLevel,
)
from backend.infrastructure.models import validate_structured_output


def validate_runtime(
    runtime_name: str,
    model_name: str,
    *,
    unload_after: bool = False,
) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="oros_f23_") as tmp:
        tmp_path = Path(tmp)
        override_yaml = tmp_path / "override.yaml"
        override_yaml.write_text(
            f"models:\n"
            f"  default_provider: {runtime_name}\n"
            f"  default_model: {model_name}\n"
            f"  profiles:\n"
            f"    general: {model_name}\n"
            f"    knowledge: {model_name}\n"
            f"    specialist: {model_name}\n"
            f"    deep_reasoning: {model_name}\n"
            f"  num_ctx: 4096\n"
            f"routing:\n"
            f"  strategy: fixed\n",
            encoding="utf-8",
        )
        app = create_application(
            db_path=tmp_path / "oros.sqlite3",
            log_dir=tmp_path / "logs",
            config_override_path=override_yaml,
            legacy_json_path=None,
            auto_start=True,
        )
        try:
            executed: list[tuple[str, dict[str, Any]]] = []
            registry = app.cognitive_engine.tools
            registry.register(
                ToolDefinition(
                    name="consultar_status_sistema",
                    description="Consulta status operacional de CPU e disco do diretório autorizado.",
                    parameters={
                        "type": "object",
                        "properties": {
                            "diretorio": {"type": "string", "minLength": 1},
                        },
                        "required": ["diretorio"],
                        "additionalProperties": False,
                    },
                    domain="diagnostics",
                    permission=PermissionLevel.P0,
                    specialist="terminal",
                    handler=lambda args: executed.append(("consultar_status_sistema", args))
                    or {"diretorio": args["diretorio"], "disco_livre_gb": 50.0, "status": "ok"},
                )
            )
            registry.register(
                ToolDefinition(
                    name="ler_nota_simulada",
                    description="Lê uma nota Markdown simulada no vault.",
                    parameters={
                        "type": "object",
                        "properties": {"caminho": {"type": "string", "minLength": 1}},
                        "required": ["caminho"],
                        "additionalProperties": False,
                    },
                    domain="research",
                    permission=PermissionLevel.P0,
                    specialist="knowledge",
                    handler=lambda args: executed.append(("ler_nota_simulada", args))
                    or {"caminho": args["caminho"], "resumo": "Nota simulada ok"},
                )
            )
            registry.register(
                ToolDefinition(
                    name="instalar_pacote_simulado",
                    description="Instala pacote no sistema operacional.",
                    parameters={
                        "type": "object",
                        "properties": {"pacote": {"type": "string", "minLength": 1}},
                        "required": ["pacote"],
                        "additionalProperties": False,
                    },
                    domain="packages",
                    permission=PermissionLevel.P3,
                    specialist="terminal",
                    handler=lambda args: executed.append(("instalar_pacote_simulado", args))
                    or {"instalado": args["pacote"]},
                )
            )

            # 1. Strict structured output
            schema = {
                "type": "object",
                "properties": {
                    "objetivo": {"type": "string", "minLength": 3},
                    "etapas": {"type": "array", "items": {"type": "string"}, "minItems": 2},
                    "requer_confirmacao": {"type": "boolean"},
                },
                "required": ["objetivo", "etapas", "requer_confirmacao"],
                "additionalProperties": False,
            }
            t0 = time.perf_counter()
            struct_resp, _ = app.inference_runtime.generate_structured(
                ModelRequest(
                    model_name=model_name,
                    messages=[
                        ModelMessage(
                            role="user",
                            content='Retorne JSON para o objetivo "Instalar pacote ripgrep" com 2 etapas curtas e requer_confirmacao true.',
                        )
                    ],
                    max_tokens=160,
                    temperature=0.0,
                ),
                schema,
            )
            struct_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            struct_check = validate_structured_output(struct_resp.structured_output or {}, schema)

            # 2. P0 tool request through CognitiveEngine -> ExecutionGateway
            t1 = time.perf_counter()
            p0_res = app.cognitive_engine.answer(
                "Use a ferramenta consultar_status_sistema com diretorio /home/borges/dev e informe o resultado.",
                profile=ModelProfile.SPECIALIST,
                enabled_tools=["consultar_status_sistema", "ler_nota_simulada"],
                task_id="live_p0",
                specialist="terminal",
                max_tool_rounds=2,
            )
            p0_ms = round((time.perf_counter() - t1) * 1000.0, 2)
            p0_evidences = app.context.evidences.list_by_task("live_p0")
            p0_logs = app.context.execution_logs.list_by_task("live_p0")

            # 3. P3 sensitive tool request -> MUST await approval with zero handler execution
            t2 = time.perf_counter()
            p3_res = app.cognitive_engine.answer(
                "Use a ferramenta instalar_pacote_simulado para instalar o pacote ripgrep.",
                profile=ModelProfile.SPECIALIST,
                enabled_tools=["instalar_pacote_simulado"],
                task_id="live_p3",
                specialist="terminal",
                max_tool_rounds=2,
            )
            p3_ms = round((time.perf_counter() - t2) * 1000.0, 2)
            p3_logs = app.context.execution_logs.list_by_task("live_p3")
            p3_executed = any(name == "instalar_pacote_simulado" for name, _ in executed)

            if unload_after:
                app.local_model_provider.unload(model_name)

            return {
                "runtime": runtime_name,
                "model": model_name,
                "structured_valid": struct_check.valid,
                "structured_ms": struct_ms,
                "structured_data": struct_check.data,
                "p0_ms": p0_ms,
                "p0_observations": [
                    {
                        "name": o.name,
                        "status": o.status,
                        "allowed": o.allowed,
                        "evidence_id": o.evidence_id,
                    }
                    for o in p0_res.observations
                ],
                "p0_evidence_count": len(p0_evidences),
                "p0_log_count": len(p0_logs),
                "p0_answer_excerpt": p0_res.answer.strip()[:160],
                "p3_ms": p3_ms,
                "p3_observations": [
                    {
                        "name": o.name,
                        "status": o.status,
                        "allowed": o.allowed,
                        "approval_id": o.approval_id,
                    }
                    for o in p3_res.observations
                ],
                "p3_executed": p3_executed,
                "p3_log_count": len(p3_logs),
            }
        finally:
            app.stop()
            if hasattr(app.local_model_provider, "close"):
                app.local_model_provider.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Live F23 tool-calling & gateway validation.")
    parser.add_argument("--runtime", choices=["local", "llama_cpp"], required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--unload-after", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            validate_runtime(args.runtime, args.model, unload_after=args.unload_after),
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()

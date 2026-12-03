"""Spector task configuration over the shared Core inference runtime."""

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelMessage, ModelRequest, ModelResponse, RoutingDecision
from backend.infrastructure.models.inference_runtime import InferenceRuntime


class SpectorInference:
    def __init__(self, config: ConfigManager, runtime: InferenceRuntime) -> None:
        self._config = config
        self._runtime = runtime

    def run(
        self,
        task_kind: str,
        messages: list[ModelMessage],
        *,
        response_schema: dict | None = None,
        tools: list[dict] | None = None,
        attribution: dict[str, str] | None = None,
    ) -> tuple[ModelResponse, RoutingDecision]:
        cfg = self._config.get().spector
        if not cfg.enabled:
            raise RuntimeError("Spector is disabled")
        provider = cfg.task_providers.get(task_kind, cfg.default_provider)
        model = cfg.task_models.get(task_kind)
        if provider == "openai" and model is None:
            model = cfg.openai_model
        metadata = {"task_kind": task_kind, "preferred_runtime": provider, "module": "spector"}
        if provider != "openai":
            metadata.update({"available_runtimes": [provider], "strict_capabilities": True})
        if attribution:
            metadata.update({key: value for key, value in attribution.items() if key in {"task_id", "campaign_id", "agent_id"}})
        request = ModelRequest(
            messages=messages,
            model_name=model,
            response_schema=response_schema,
            tools=tools or [],
            max_tokens=cfg.max_output_tokens,
            metadata=metadata,
        )
        return self._runtime.infer(request)

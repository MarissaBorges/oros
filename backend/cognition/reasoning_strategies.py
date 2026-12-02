"""Bounded strategies for chaining, parallel work, evaluation and structure."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Callable, TypeVar

from backend.contracts.models import ModelMessage, ModelRequest, ModelResponse
from backend.infrastructure.models.inference_runtime import InferenceRuntime
from .evaluator import Evaluator

T = TypeVar("T")


class ReasoningStrategies:
    def __init__(self, runtime: InferenceRuntime, evaluator: Evaluator | None = None) -> None:
        self.runtime = runtime
        self.evaluator = evaluator or Evaluator()

    def prompt_chain(self, requests: list[ModelRequest]) -> list[ModelResponse]:
        if not 1 <= len(requests) <= 8:
            raise ValueError("Chain must contain 1 to 8 steps")
        results: list[ModelResponse] = []
        for request in requests:
            current = request.model_copy(deep=True)
            if results:
                current.messages.append(ModelMessage(role="user", content="Previous step result:\n" + results[-1].content[:3000]))
            response, _ = self.runtime.infer(current)
            results.append(response)
        return results

    @staticmethod
    def parallel_independent(items: list[T], operation: Callable[[T], T], *, max_workers: int = 3) -> list[T]:
        if not 1 <= max_workers <= 8 or len(items) > 16:
            raise ValueError("Parallel work exceeds configured bounds")
        with ThreadPoolExecutor(max_workers=max_workers) as pool:
            return list(pool.map(operation, items))

    @staticmethod
    def few_shot(request: ModelRequest, examples: list[tuple[str, str]]) -> ModelRequest:
        if len(examples) > 5:
            raise ValueError("Too many examples")
        copy = request.model_copy(deep=True)
        shots = [ModelMessage(role=role, content=text[:2000])
                 for question, answer in examples for role, text in (("user", question), ("assistant", answer))]
        offset = 1 if copy.messages and copy.messages[0].role == "system" else 0
        copy.messages[offset:offset] = shots
        return copy

    @staticmethod
    def structured(request: ModelRequest, schema: dict) -> ModelRequest:
        return request.model_copy(deep=True, update={"response_schema": schema})

    def evaluator_optimizer(self, request: ModelRequest, criteria: list[str], *, max_rounds: int = 2) -> tuple[str, bool]:
        initial, _ = self.runtime.infer(request)

        def revise(draft, evaluation):
            amended = request.model_copy(deep=True)
            amended.messages.extend([
                ModelMessage(role="assistant", content=draft),
                ModelMessage(role="user", content="Revise to address: " + ", ".join(evaluation.missing)),
            ])
            response, _ = self.runtime.infer(amended)
            return response.content

        answer, result = self.evaluator.refine(initial.content, criteria=criteria, revise=revise, max_rounds=max_rounds)
        return answer, result.passed

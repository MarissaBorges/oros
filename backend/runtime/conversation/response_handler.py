"""Honest conversational response formatter for immediate confirmations and task updates."""

from __future__ import annotations

from typing import Any

from backend.contracts.tasks import Task


class ResponseHandler:
    """Formats immediate acknowledgements and non-blocking conversational replies."""

    def build_acknowledgement(self, task: Task) -> str:
        return (
            f"Iniciei '{task.description}' em segundo plano "
            f"(tarefa {task.id}) e aviso assim que houver novidades ou conclusão."
        )

    def build_task_list_response(self, tasks: list[Task]) -> str:
        if not tasks:
            return "Não há tarefas registradas no momento."
        lines = [
            f"- {t.id} [{t.state.value}]: {t.description}" for t in tasks[:10]
        ]
        return "Tarefas recentes:\n" + "\n".join(lines)

    def build_task_action_response(self, action: str, task: Task) -> str:
        labels = {
            "cancel": "cancelada",
            "pause": "pausada",
            "resume": "retomada",
        }
        verb = labels.get(action, action)
        return f"Tarefa {task.id} {verb} (estado atual: {task.state.value})."

    def build_direct_reply(
        self,
        message: str,
        *,
        history: list[dict[str, Any]],
        active_tasks: list[Task],
    ) -> str:
        if message.strip().casefold().strip(" .!?") in {"oi", "olá", "ola", "oi oros"}:
            return "Olá."
        bg_note = (
            f" ({len(active_tasks)} tarefa(s) em execução paralela no momento)"
            if active_tasks
            else ""
        )
        return (
            f"Recebi sua mensagem: \"{message.strip()}\"{bg_note}. "
            f"Histórico da sessão: {len(history)} registro(s)."
        )

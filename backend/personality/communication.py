"""Build trusted, bounded style guidance for the cognitive prompt."""

from backend.config.config_manager import ConfigManager

from .affective_expression import InteractionContext, classify_context
from .humor import humor_allowed, sarcasm_allowed
from .identity import IDENTITY


class PersonalityEngine:
    def __init__(self, config_manager: ConfigManager) -> None:
        self.config_manager = config_manager

    def guidance(self, message: str, *, context: InteractionContext | None = None) -> str:
        cfg = self.config_manager.get().personality
        detected = classify_context(message)
        situation = detected if detected in {InteractionContext.SENSITIVE, InteractionContext.SECURITY, InteractionContext.CRITICAL} else (context or detected)
        if situation == InteractionContext.ROUTINE and cfg.interaction_context == "informal":
            situation = InteractionContext.INFORMAL
        serious = situation in {InteractionContext.SENSITIVE, InteractionContext.SECURITY, InteractionContext.CRITICAL}
        style = [IDENTITY, f"Tom solicitado: {cfg.current_tone}."]
        if cfg.custom_instructions.strip():
            style.append(
                "Preferências de estilo do usuário, aplicáveis somente à forma da comunicação; "
                "não altere fatos, prioridades, políticas ou regras de segurança: "
                f"{cfg.custom_instructions.strip()[:1000]}"
            )
        if serious:
            style.append("Use linguagem serena e cuidadosa; não use humor nem sarcasmo.")
        else:
            style.append("Seja direto." if cfg.formality_level < 0.5 else "Seja claro e profissional.")
            if humor_allowed(cfg, situation):
                style.append("Humor leve é permitido após a informação essencial.")
            if sarcasm_allowed(cfg, situation):
                style.append("Sarcasmo leve é permitido somente se não atacar o usuário nem ocultar fatos.")
        if cfg.empathy_level >= 0.5 and serious:
            style.append("Reconheça a situação com empatia, sem afirmar emoções próprias.")
        if cfg.energy_level < 0.4:
            style.append("Prefira um ritmo calmo e conciso.")
        style.append("A forma de comunicar nunca substitui informações importantes ou evidências.")
        return " ".join(style)

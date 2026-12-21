"""Conservative post-transcription normalization and alias correction without hallucination."""

from __future__ import annotations

import re
from collections import Counter

from backend.speech.contracts import CorrectionEdit, PostCorrectionResult

from .vocabulary import SpeechVocabulary

_HALLUCINATIONS = frozenset(
    {
        "legendas pela comunidade amara.org",
        "obrigado por assistir",
        "obrigado por assistir!",
        "obrigada por assistir",
        "obrigada por assistir!",
        "inscreva-se no canal",
        "subtitles by the amara.org community",
        "tchau",
        "e aí?",
        "e aí!",
        "o que é isso?",
        "o que é?",
        "vamos!",
        "um, um, um...",
        "...",
        ".",
    }
)

_PHONETIC_FIXES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"\bol[aá][\s\-]+los\b", re.IGNORECASE), "Olá, OROS", "phonetic:ola_oros"),
    (
        re.compile(
            r"\b(?:hor[oó]is|horos|h[oó]ros|[oó]ros|or[oó]s|joros|horus|h[oó]rus|oros)\b",
            re.IGNORECASE,
        ),
        "OROS",
        "phonetic:oros",
    ),
    (re.compile(r"\bque\s+oras\b", re.IGNORECASE), "que horas", "phonetic:que_horas"),
    (re.compile(r"\bquais\s+oras\b", re.IGNORECASE), "quais horas", "phonetic:quais_horas"),
    (re.compile(r"\bque\s+ora\s+[eé]\b", re.IGNORECASE), "que horas são", "phonetic:que_horas_sao"),
    (re.compile(r"\bcintinel\b", re.IGNORECASE), "Sentinel", "phonetic:sentinel"),
    (re.compile(r"\bantigravidade\b", re.IGNORECASE), "Antigravity", "phonetic:antigravity"),
)

_SINGLE_LETTER_MAP: dict[str, str] = {
    **{chr(c): chr(c) for c in range(ord("a"), ord("z") + 1)},
    "á": "a",
    "à": "a",
    "é": "e",
    "ê": "e",
    "í": "i",
    "ó": "o",
    "ô": "o",
    "ú": "u",
}

_UNAMBIGUOUS_LETTER_NAMES: dict[str, str] = {
    "bê": "b",
    "cê": "c",
    "dê": "d",
    "efe": "f",
    "éfe": "f",
    "gê": "g",
    "agá": "h",
    "jota": "j",
    "ká": "k",
    "eme": "m",
    "ene": "n",
    "pê": "p",
    "quê": "q",
    "erre": "r",
    "tê": "t",
    "vê": "v",
    "dáblio": "w",
    "dábliu": "w",
    "xis": "x",
    "ípsilon": "y",
    "ipsilon": "y",
    "zê": "z",
}

_STANDALONE_LETTER_MAP: dict[str, str] = {**_SINGLE_LETTER_MAP, **_UNAMBIGUOUS_LETTER_NAMES}
_CUED_LETTER_MAP: dict[str, str] = {
    **_STANDALONE_LETTER_MAP,
    "ele": "l",
    "éle": "l",
    "esse": "s",
    "cá": "k",
    "ka": "k",
    "aga": "h",
}

_UPPER_TECH_ACRONYMS = frozenset(
    {
        "cli",
        "ssh",
        "api",
        "url",
        "sql",
        "cpu",
        "gpu",
        "tts",
        "stt",
        "vad",
        "ram",
        "ssd",
        "usb",
        "pdf",
        "html",
        "css",
        "json",
        "yaml",
    }
)
_CONSONANT_LETTERS = frozenset("bcdfghjklmnpqrstvwxyz")
_UNIX_PATH_ROOTS = frozenset(
    {
        "home",
        "dev",
        "tmp",
        "etc",
        "var",
        "usr",
        "opt",
        "root",
        "mnt",
        "srv",
        "borges",
        "oros",
        "cache",
        "config",
        "local",
    }
)

_STANDALONE_TOK_PATTERN = "|".join(
    sorted((re.escape(k) for k in _STANDALONE_LETTER_MAP), key=len, reverse=True)
)
_CUED_TOK_PATTERN = "|".join(
    sorted((re.escape(k) for k in _CUED_LETTER_MAP), key=len, reverse=True)
)

_CUED_DOT_SPELL_RE = re.compile(
    rf"(?P<prefix>(?:^|(?<=\s)|(?<=[a-z0-9À-ÿ]))(?:ponto\b|\.)[ \t]*)"
    rf"(?P<seq>(?:{_CUED_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_CUED_TOK_PATTERN}))+)"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_EXPLICIT_SPELL_CUE_RE = re.compile(
    rf"(?P<cue>\b(?:soletrando|se\s+escreve|com\s+as\s+letras)[ \t:]+)"
    rf"(?P<seq>(?:{_CUED_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_CUED_TOK_PATTERN}))+)"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_STANDALONE_SPELL_RE = re.compile(
    rf"(?<![A-Za-z0-9À-ÿ./-])"
    rf"(?P<seq>(?:{_STANDALONE_TOK_PATTERN})(?:(?:[ \t]*[, \-]+[ \t]*|[ \t]+)(?:{_STANDALONE_TOK_PATTERN})){{2,}})"
    rf"(?![A-Za-z0-9À-ÿ])",
    re.IGNORECASE,
)
_SPOKEN_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9/_-])barra\s+([A-Za-z0-9._-]+(?:\s+barra\s+[A-Za-z0-9._-]+)*)",
    re.IGNORECASE,
)


def _format_joined_letters(letters: str, *, upper_acronyms: bool = True) -> str:
    if upper_acronyms and letters in _UPPER_TECH_ACRONYMS:
        return letters.upper()
    return letters


def reassemble_spelled_sequences(text: str) -> str:
    """Reassemble spoken Portuguese letter-by-letter spelling without touching normal prose."""

    def _decode_tokens(seq: str, token_map: dict[str, str]) -> tuple[list[str], int, bool]:
        raw_parts = re.split(r"[ \t]*[, \-]+[ \t]*|[ \t]+", seq.strip())
        letters: list[str] = []
        for part in raw_parts:
            ch = token_map.get(part.casefold())
            if ch is None:
                return [], 0, False
            letters.append(ch)
        consonants = sum(1 for ch in letters if ch in _CONSONANT_LETTERS)
        has_explicit_sep = bool(re.search(r"[,\-]", seq))
        return letters, consonants, has_explicit_sep

    def _dot_repl(match: re.Match[str]) -> str:
        letters, consonants, _ = _decode_tokens(match.group("seq"), _CUED_LETTER_MAP)
        if len(letters) < 2 or consonants < 1:
            return match.group(0)
        return "." + "".join(letters)

    out = _CUED_DOT_SPELL_RE.sub(_dot_repl, text)

    def _cue_repl(match: re.Match[str]) -> str:
        letters, _, _ = _decode_tokens(match.group("seq"), _CUED_LETTER_MAP)
        if len(letters) < 2:
            return match.group(0)
        return match.group("cue") + _format_joined_letters("".join(letters))

    out = _EXPLICIT_SPELL_CUE_RE.sub(_cue_repl, out)

    def _standalone_repl(match: re.Match[str]) -> str:
        seq = match.group("seq")
        letters, consonants, has_explicit_sep = _decode_tokens(seq, _STANDALONE_LETTER_MAP)
        if len(letters) < 3:
            return match.group(0)
        if consonants < 2 and not (has_explicit_sep and consonants >= 1):
            return match.group(0)
        return _format_joined_letters("".join(letters))

    return _STANDALONE_SPELL_RE.sub(_standalone_repl, out)


def normalize_spoken_tech_text(text: str) -> str:
    """Normalize Whisper PT-BR phonetic corruptions for dotfiles, paths, spelling, and CLI terms."""
    if not text:
        return ""

    out = reassemble_spelled_sequences(text)

    out = re.sub(
        r"\b(?:\.|(?:ponto|quando|dot)\s+)(?:cache|queix|queche|qu[ée]chi|caxe|caixe|kash|cash|caixa)\b",
        ".cache",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:ponto|dot)\s+(confidu|config|local|venv|env|git|ssh|bashrc|zshrc|profile|"
        r"gitignore|envrc|npmrc|dockerignore|vscode|gemini|openjarvis)\b",
        lambda m: "." + ("config" if m.group(1).casefold() == "confidu" else m.group(1).casefold()),
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(arquivo|abrir|abra|editar|edite|ler|leia|ver|apagar|remover|pasta)\s+ponto\s+em(?:\s+v)?\b",
        r"\1 .env",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bponto\s+vem\b(?=\s+(?:usando|com|no|na|do|da|em|para|pytest|python|teste))",
        ".venv",
        out,
        flags=re.IGNORECASE,
    )
    # Contextual dotfile: only after a directory noun (pasta/diretório/
    # arquivo) does "ponto cache" / glued "passaponto-cache" mean ".cache".
    # Elsewhere "ponto" + "cache" stays literal (no global phonetic swap).
    out = re.sub(
        r"\b(?:(pasta|diret[óo]rio|arquivo)\s+)?passaponto[\s\-]*(?:cache|caixa|caixe|queix)\b",
        lambda m: f"{m.group(1)} .cache" if m.group(1) else "pasta .cache",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(pasta|diret[óo]rio|arquivo)\s+ponto[\s\-]+cache\b",
        r"\1 .cache",
        out,
        flags=re.IGNORECASE,
    )

    out = re.sub(
        r"\b(pasta|diret[óo]rio|arquivo)\s*,?\s*\.([A-Za-z0-9_-]+)\b",
        lambda m: f"{m.group(1)} .{m.group(2).lower()}",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\barquivo([a-z0-9_-]+\.[a-z0-9]+)\b",
        r"arquivo \1",
        out,
        flags=re.IGNORECASE,
    )

    out = re.sub(
        r"\b([A-Za-z0-9_-]+)\s+ponto\s+(py|js|ts|tsx|jsx|json|css|html|md|sh|txt|yml|yaml|"
        r"toml|log|sql|sqlite3|conf|cfg|ini|service|env)\b",
        lambda m: f"{m.group(1)}.{m.group(2).lower()}",
        out,
        flags=re.IGNORECASE,
    )

    def _path_repl(match: re.Match[str]) -> str:
        segments = [seg.strip() for seg in re.split(r"\s+barra\s+", match.group(1), flags=re.IGNORECASE)]
        if not segments:
            return match.group(0)
        first = segments[0].casefold()
        if first not in _UNIX_PATH_ROOTS and not first.startswith("."):
            return match.group(0)
        return "/" + "/".join(segments)

    out = _SPOKEN_PATH_RE.sub(_path_repl, out)

    out = re.sub(
        r"\bpassa(\s+(?:\.[a-z0-9_-]+|ponto\s+\w+|home|tmp|dev|cache)\b)",
        r"pasta\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\bpagar(\s+(?:a|as|o|os|essa|esta|esse|este|minha|meu)?\s*(?:pasta|diret[óo]rio|arquivo|cache|\.[a-z0-9_-]+))",
        r"apagar\1",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\bpac[\s\-]?m[ae]n\b", "pacman", out, flags=re.IGNORECASE)
    out = re.sub(
        r"\b(?:win[\s\-]?get|u?inguet[ei]|winguet[ei]|uinget|uinguit)\b",
        "winget",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(
        r"\b(?:apelende|applende|app\s+lente|hiperland|haiperland|hyperland|iperl[âa]ndia)\b",
        "Hyprland",
        out,
        flags=re.IGNORECASE,
    )
    out = re.sub(r"\b(?:p[\s\-]?teste?|pai\s*teste?)\b", "pytest", out, flags=re.IGNORECASE)
    if re.search(
        r"\b(?:pasta|diret[óo]rio|limp\w*|apag\w*|remov\w*|pacman|disco|mem[óo]ria|sistema)\b",
        out,
        re.IGNORECASE,
    ):
        out = re.sub(r"\b(?:caixe|queix|queche|qu[ée]chi|caxe)\b", "cache", out, flags=re.IGNORECASE)

    return out


class ConservativePostCorrector:
    """Normalize ASR loops and replace unambiguous technical aliases without inventing words."""

    def __init__(
        self,
        vocabulary: SpeechVocabulary | None = None,
        *,
        conservative: bool = True,
    ) -> None:
        self.vocabulary = vocabulary or SpeechVocabulary()
        self.conservative = conservative
        self._vocab_rules = self.vocabulary.phonetic_alias_rules()

    def process(self, raw_text: str) -> PostCorrectionResult:
        text = re.sub(r"\s+", " ", (raw_text or "")).strip()
        if not text:
            return PostCorrectionResult(raw_text=raw_text or "", normalized_text="", corrected_text="")

        # Whisper can turn steady microphone noise into a repeated word or short
        # fragment. Reject the whole loop before normalization can turn it into
        # a plausible command.
        tokens = re.findall(r"[\wÀ-ÿ]+", text.casefold())
        if len(tokens) >= 5:
            dominant_count = Counter(tokens).most_common(1)[0][1]
            if dominant_count >= 4 and dominant_count / len(tokens) >= 0.4:
                return PostCorrectionResult(
                    raw_text=raw_text,
                    normalized_text="",
                    corrected_text="",
                    hallucination_filtered=True,
                )

        parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
        if len(parts) >= 3:
            folded_parts = [re.sub(r"[^\wÀ-ÿ ]+", "", p.casefold()).strip() for p in parts]
            if len({p for p in folded_parts if p}) == 1:
                single = parts[0]
                if len(single.split()) <= 4:
                    return PostCorrectionResult(
                        raw_text=raw_text,
                        normalized_text="",
                        corrected_text="",
                        hallucination_filtered=True,
                    )
                text = single

        text = re.sub(r"\b((?:[\wÀ-ÿ]+\s+){1,5})\1{2,}", r"\1", text, flags=re.IGNORECASE).strip()

        edits: list[CorrectionEdit] = []
        for pattern, replacement, rule_name in _PHONETIC_FIXES:
            def _track_fixed(m: re.Match[str], rep: str = replacement, r: str = rule_name) -> str:
                if m.group(0) != rep:
                    edits.append(CorrectionEdit(original=m.group(0), replacement=rep, rule=r))
                return rep

            text = pattern.sub(_track_fixed, text)

        normalized = normalize_spoken_tech_text(text)

        folded = normalized.casefold().strip()
        if folded in _HALLUCINATIONS or re.fullmatch(r"(?:um|uh|ah|ãh|hm+|eh+)[.,!? ]*", folded):
            return PostCorrectionResult(
                raw_text=raw_text,
                normalized_text="",
                corrected_text="",
                edits=edits,
                hallucination_filtered=True,
            )

        candidate = normalized
        alias_edits: list[CorrectionEdit] = []
        for pattern, replacement, rule_name in self._vocab_rules:
            def _track_vocab(m: re.Match[str], rep: str = replacement, r: str = rule_name) -> str:
                if m.group(0) != rep:
                    alias_edits.append(CorrectionEdit(original=m.group(0), replacement=rep, rule=r))
                return rep

            candidate = pattern.sub(_track_vocab, candidate)

        guard_triggered = False
        if self.conservative and alias_edits:
            if len(candidate.split()) > len(normalized.split()):
                candidate = normalized
                alias_edits = []
                guard_triggered = True

        return PostCorrectionResult(
            raw_text=raw_text,
            normalized_text=normalized,
            corrected_text=candidate,
            edits=[*edits, *alias_edits],
            hallucination_filtered=False,
            conservative_guard_triggered=guard_triggered,
        )

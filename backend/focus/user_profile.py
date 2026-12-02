"""Local profile with explicit per-field consent for sensitive information."""


class UserProfile:
    SENSITIVE_FIELDS = frozenset({"health", "mental_health", "religion", "politics", "sexuality"})
    ORDINARY_FIELDS = frozenset({"name", "communication_preference", "work_schedule", "projects"})

    def __init__(self) -> None:
        self._values: dict[str, str] = {}
        self._consented: set[str] = set()

    def consent(self, field: str) -> None:
        if field not in self.SENSITIVE_FIELDS:
            raise ValueError("Unknown sensitive field")
        self._consented.add(field)

    def set(self, field: str, value: str) -> None:
        if field not in self.SENSITIVE_FIELDS | self.ORDINARY_FIELDS:
            raise ValueError("Unknown profile field")
        if field in self.SENSITIVE_FIELDS and field not in self._consented:
            raise PermissionError("Explicit consent is required for sensitive fields")
        if not field.strip() or not value.strip():
            raise ValueError("Field and value are required")
        self._values[field] = value

    def get(self, field: str) -> str | None:
        return self._values.get(field)

    def revoke(self, field: str) -> None:
        self._consented.discard(field)
        self._values.pop(field, None)

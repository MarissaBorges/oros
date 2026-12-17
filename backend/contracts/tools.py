"""Strict Pydantic v2 contracts for tool calling and structured output (Etapa 2.3)."""

from __future__ import annotations

import json
from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from .common import BaseContract, make_id, utc_now
from .policies import PermissionLevel


def _matches_json_type(value: Any, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "null":
        return value is None
    return True


def validate_json_schema(
    value: Any,
    schema: dict[str, Any],
    path: str = "$",
    *,
    reject_additional_by_default: bool = False,
) -> list[str]:
    """Validate a JSON-compatible value against a JSON Schema subset."""
    errors: list[str] = []
    expected_type = schema.get("type")
    if expected_type is not None:
        allowed_types = (
            [expected_type] if isinstance(expected_type, str) else list(expected_type)
        )
        if not any(_matches_json_type(value, t) for t in allowed_types):
            errors.append(f"{path}: expected type {expected_type}, got {type(value).__name__}")
            return errors

    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: value {value!r} not in enum {schema['enum']!r}")

    if isinstance(value, str):
        if "minLength" in schema and len(value) < int(schema["minLength"]):
            errors.append(f"{path}: length < minLength ({schema['minLength']})")
        if "maxLength" in schema and len(value) > int(schema["maxLength"]):
            errors.append(f"{path}: length > maxLength ({schema['maxLength']})")

    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: value {value} < minimum {schema['minimum']}")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: value {value} > maximum {schema['maximum']}")

    if isinstance(value, list):
        if "minItems" in schema and len(value) < int(schema["minItems"]):
            errors.append(f"{path}: len < minItems ({schema['minItems']})")
        if "maxItems" in schema and len(value) > int(schema["maxItems"]):
            errors.append(f"{path}: len > maxItems ({schema['maxItems']})")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, item in enumerate(value):
                errors.extend(
                    validate_json_schema(
                        item,
                        item_schema,
                        f"{path}[{idx}]",
                        reject_additional_by_default=reject_additional_by_default,
                    )
                )

    if isinstance(value, dict):
        properties = schema.get("properties")
        props_dict = properties if isinstance(properties, dict) else {}
        required = schema.get("required") or []
        for req_key in required:
            if req_key not in value:
                errors.append(f"{path}.{req_key}: missing required field")
        add_props = schema.get("additionalProperties")
        disallow_extra = add_props is False or (
            reject_additional_by_default and add_props is not True
        )
        if disallow_extra:
            for key in value:
                if key not in props_dict:
                    errors.append(f"{path}.{key}: unexpected additional property")
        for key, item_val in value.items():
            if key in props_dict and isinstance(props_dict[key], dict):
                errors.extend(
                    validate_json_schema(
                        item_val,
                        props_dict[key],
                        f"{path}.{key}",
                        reject_additional_by_default=reject_additional_by_default,
                    )
                )

    return errors


class ToolCallStatus(str, Enum):
    """Execution outcome status for a gateway-governed tool request."""

    COMPLETED = "completed"
    PARTIALLY_COMPLETED = "partially_completed"
    UNVERIFIED = "unverified"
    AWAITING_APPROVAL = "awaiting_approval"
    BLOCKED = "blocked"
    FAILED = "failed"


class ToolCallRequest(BaseContract):
    """Structured tool-call request emitted by a model (never executes directly)."""

    call_id: str = Field(default_factory=lambda: make_id("call"), min_length=1)
    tool_name: str = Field(min_length=1)
    arguments: dict[str, Any] = Field(default_factory=dict)
    specialist: str | None = None
    task_id: str | None = None
    correlation_id: str | None = None
    approval_id: str | None = None

    @field_validator("tool_name")
    @classmethod
    def _validate_tool_name(cls, value: str) -> str:
        if not value.isidentifier():
            raise ValueError("tool_name must be a valid identifier")
        return value

    @classmethod
    def from_provider_call(
        cls,
        raw_call: dict[str, Any],
        *,
        specialist: str | None = None,
        task_id: str | None = None,
        correlation_id: str | None = None,
        approval_id: str | None = None,
    ) -> "ToolCallRequest":
        """Parse an OpenAI/Ollama tool call dictionary into a strict ToolCallRequest."""
        if not isinstance(raw_call, dict):
            raise ValueError("Tool call entry must be a mapping")
        fn = raw_call.get("function")
        if not isinstance(fn, dict):
            raise ValueError("Tool call missing function object")
        name = fn.get("name")
        if not isinstance(name, str) or not name.isidentifier():
            raise ValueError("Tool call missing valid identifier name")
        raw_args = fn.get("arguments", {})
        if raw_args is None:
            parsed_args: dict[str, Any] = {}
        elif isinstance(raw_args, str):
            stripped = raw_args.strip()
            decoded = json.loads(stripped) if stripped else {}
            if not isinstance(decoded, dict):
                raise ValueError("Tool call arguments must decode to an object")
            parsed_args = decoded
        elif isinstance(raw_args, dict):
            parsed_args = dict(raw_args)
        else:
            raise ValueError("Tool call arguments must be an object or JSON string")
        raw_id = raw_call.get("id")
        call_id = str(raw_id).strip() if isinstance(raw_id, str) and raw_id.strip() else make_id("call")
        return cls(
            call_id=call_id,
            tool_name=name,
            arguments=parsed_args,
            specialist=specialist,
            task_id=task_id,
            correlation_id=correlation_id,
            approval_id=approval_id,
        )


class ToolExecutionResult(BaseContract):
    """Audited result returned by ExecutionGateway for a ToolCallRequest."""

    call_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=1)
    status: ToolCallStatus
    allowed: bool
    specialist: str | None = None
    action_ref: str | None = None
    approval_id: str | None = None
    evidence_id: str | None = None
    result: Any = None
    observed_result: str | None = None
    verification_status: str = "not_applicable"
    observed_effect: str | None = None
    error: str | None = None
    created_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _enforce_evidence_for_completed(self) -> "ToolExecutionResult":
        if self.status == ToolCallStatus.COMPLETED:
            if not self.allowed:
                raise ValueError("Completed ToolExecutionResult must have allowed=True")
            if self.action_ref and (
                not self.evidence_id
                or not (self.observed_result and self.observed_result.strip())
            ):
                raise ValueError(
                    "Completed gateway execution with action_ref requires evidence_id and observed_result"
                )
        return self


class StructuredOutputValidation(BaseContract):
    """Result of strict schema/Pydantic validation for structured model output."""

    valid: bool
    schema_name: str = Field(default="structured_output", min_length=1)
    data: dict[str, Any] | None = None
    errors: list[str] = Field(default_factory=list)
    raw_excerpt: str = ""


class ToolSpecSummary(BaseContract):
    """Descriptor for registered tools grouped by specialist and permission level."""

    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    specialist: str = Field(default="general", min_length=1)
    permission: PermissionLevel
    parameters: dict[str, Any] = Field(default_factory=dict)


def validate_structured_output(
    payload: str | dict[str, Any],
    schema: dict[str, Any] | type[BaseModel],
    *,
    schema_name: str = "structured_output",
) -> StructuredOutputValidation:
    """Validate structured JSON text or dict against a JSON Schema or Pydantic model."""
    raw_excerpt = (payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False))[:300]
    try:
        parsed = json.loads(payload) if isinstance(payload, str) else payload
    except (json.JSONDecodeError, TypeError) as exc:
        return StructuredOutputValidation(
            valid=False,
            schema_name=schema_name,
            errors=[f"invalid JSON: {exc}"],
            raw_excerpt=raw_excerpt,
        )
    if not isinstance(parsed, dict):
        return StructuredOutputValidation(
            valid=False,
            schema_name=schema_name,
            errors=["structured output must be a JSON object"],
            raw_excerpt=raw_excerpt,
        )
    if isinstance(schema, type) and issubclass(schema, BaseModel):
        try:
            validated = schema.model_validate(parsed)
        except ValidationError as exc:
            return StructuredOutputValidation(
                valid=False,
                schema_name=schema.__name__,
                errors=[err["msg"] for err in exc.errors()],
                raw_excerpt=raw_excerpt,
            )
        return StructuredOutputValidation(
            valid=True,
            schema_name=schema.__name__,
            data=validated.model_dump(),
            raw_excerpt=raw_excerpt,
        )
    errors = validate_json_schema(parsed, schema)
    return StructuredOutputValidation(
        valid=not errors,
        schema_name=schema_name,
        data=parsed if not errors else None,
        errors=errors,
        raw_excerpt=raw_excerpt,
    )

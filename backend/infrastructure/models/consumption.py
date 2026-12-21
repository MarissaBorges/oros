"""Central, persistent budget admission and usage accounting for inference."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from backend.config.config_manager import ConfigManager
from backend.contracts.models import ModelRequest, ModelResponse
from backend.infrastructure.persistence.database import SQLiteDatabase
from backend.infrastructure.models.provider import CloudBudgetExceededError, ModelProviderError
from backend.intelligence.providers.catalog import is_free_cloud_model


class ConsumptionManager:
    def __init__(self, config: ConfigManager, db: SQLiteDatabase) -> None:
        self.config = config
        self.db = db

    def reserve(self, request: ModelRequest, provider: str, model: str) -> None:
        if provider in ("local", "llama_cpp"):
            return
        prices = self.config.get().models.cloud_prices_per_million.get(model)
        if prices is None:
            if is_free_cloud_model(provider, model):
                prices = (0.0, 0.0, 0.0)
            else:
                # Conservative admission cap for models without an operator price.
                # Recorded spend remains an estimate, never an asserted provider bill.
                prices = (100.0, 100.0, 100.0)
        if prices is None or any(rate < 0 for rate in prices):
            raise ModelProviderError(f"No verified price configured for {model}")
        if request.max_tokens is None:
            raise ModelProviderError("Cloud requests require max_tokens")
        if any(tool.get("type") != "function" for tool in request.tools):
            raise ModelProviderError("Built-in cloud tools require separate pricing")
        # UTF-8 byte count is a conservative upper bound for text token count.
        input_upper = len(json.dumps(
            [m.model_dump(exclude_none=True) for m in request.messages] + request.tools + [request.response_schema],
            ensure_ascii=False,
        ).encode("utf-8")) + 1024 + 64 * (len(request.messages) + len(request.tools))
        reserve_usd = (input_upper * prices[0] + request.max_tokens * prices[1]) / 1_000_000
        period = datetime.now(timezone.utc).strftime("%Y-%m")
        with self.db.transaction() as conn:
            spent = conn.execute("""
                SELECT COALESCE(SUM(COALESCE(calculated_usd, reserved_usd)), 0)
                FROM model_usage WHERE period=?
            """, (period,)).fetchone()[0]
            limit = self.config.get().models.cloud_monthly_budget_usd
            if spent + reserve_usd > limit:
                raise CloudBudgetExceededError("Cloud budget exhausted")
            meta = request.metadata
            conn.execute("""
                INSERT INTO model_usage
                (request_id, period, provider, model, module, campaign_id, task_id, agent_id,
                 reserved_usd, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'reserved', ?)
            """, (request.request_id, period, provider, model, meta.get("module"),
                  meta.get("campaign_id"), meta.get("task_id"), meta.get("agent_id"),
                  reserve_usd, datetime.now(timezone.utc).isoformat()))

    def settle(self, response: ModelResponse) -> tuple[float, float] | None:
        if response.provider in ("local", "llama_cpp"):
            return None
        with self.db.transaction() as conn:
            row = conn.execute("SELECT provider, model, reserved_usd FROM model_usage WHERE request_id=?", (response.request_id,)).fetchone()
            if row is None:
                raise ModelProviderError("Missing cloud budget reservation")
            if response.model_name != row["model"]:
                raise ModelProviderError("Cloud response model differs from reserved price")
            prices = self.config.get().models.cloud_prices_per_million.get(row["model"])
            if prices is None:
                prices = (0.0, 0.0, 0.0) if is_free_cloud_model(row["provider"], row["model"]) else (100.0, 100.0, 100.0)
            usage = response.usage
            cached = int(response.usage.cached_input_tokens)
            calculated = (((usage.prompt_tokens - cached) * prices[0] + cached * prices[2]
                          + usage.completion_tokens * prices[1]) / 1_000_000
                          if usage.prompt_tokens or usage.completion_tokens else None)
            conn.execute("""
                UPDATE model_usage SET input_tokens=?, output_tokens=?, cached_input_tokens=?,
                    calculated_usd=?, status='settled' WHERE request_id=?
            """, (usage.prompt_tokens, usage.completion_tokens, cached, calculated, response.request_id))
            return float(row["reserved_usd"]), calculated if calculated is not None else float(row["reserved_usd"])

    def release(self, request_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE model_usage SET reserved_usd=0.0, calculated_usd=0.0, status='released'
                WHERE request_id=? AND status='reserved'
                """,
                (request_id,),
            )

    def mark_uncertain(self, request_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE model_usage SET status='uncertain'
                WHERE request_id=? AND status='reserved'
                """,
                (request_id,),
            )

    def monthly_status(self, provider: str | None = None) -> dict[str, float | int | str]:
        period = datetime.now(timezone.utc).strftime("%Y-%m")
        sql = """
            SELECT
                COUNT(CASE WHEN status != 'released' THEN 1 END),
                COUNT(CASE WHEN status = 'settled' THEN 1 END),
                COALESCE(SUM(input_tokens), 0),
                COALESCE(SUM(output_tokens), 0),
                COALESCE(SUM(COALESCE(calculated_usd, reserved_usd)), 0)
            FROM model_usage WHERE period=?
        """
        params: list[str] = [period]
        if provider:
            sql += " AND provider=?"
            params.append(provider)
        with self.db.connect() as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
        limit = self.config.get().models.cloud_monthly_budget_usd
        spent = float(row[4] or 0.0)
        return {
            "period": period,
            "requests": int(row[0] or 0),
            "settled_requests": int(row[1] or 0),
            "input_tokens": int(row[2] or 0),
            "output_tokens": int(row[3] or 0),
            "usd": round(spent, 6),
            "limit_usd": limit,
            "remaining_usd": max(0.0, limit - spent),
        }

    def balance(self) -> dict[str, float]:
        period = datetime.now(timezone.utc).strftime("%Y-%m")
        with self.db.connect() as conn:
            spent = float(conn.execute("SELECT COALESCE(SUM(COALESCE(calculated_usd, reserved_usd)), 0) FROM model_usage WHERE period=?", (period,)).fetchone()[0])
        limit = self.config.get().models.cloud_monthly_budget_usd
        return {"limit_usd": limit, "spent_usd": spent, "remaining_usd": max(0.0, limit - spent)}

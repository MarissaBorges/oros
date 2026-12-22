"""S7 deterministic Decimal Pricing Engine grounded in the declarative Service Catalog."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

from pydantic import Field

from backend.contracts.common import BaseContract
from backend.spector.business.opportunity_intelligence import (
    QualifiedOpportunity,
    QualifiedOpportunityReport,
)
from backend.spector.business.research_controller import EconomicIntelligence
from backend.spector.business.service_catalog import DeclarativeServiceSpec, ServiceCatalogRegistry

_TWO_DP = Decimal("0.01")
_FOUR_DP = Decimal("0.0001")
_ZERO = Decimal("0.00")
_ONE = Decimal("1")
_TWELVE = Decimal("12")

PricingStatus = Literal["calculated", "estimated", "pending_configuration"]
ScopeTier = Literal["lean", "standard", "expanded"]


def _d(value: Decimal | int | float | str) -> Decimal:
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Valor monetário inválido: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError(f"Valor monetário não finito: {value!r}")
    return dec


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def validate_monetary_inputs(
    *,
    estimated_hours: Decimal,
    hourly_cost: Decimal,
    additional_costs: Decimal,
    margin_rate: Decimal,
    proportional_tax_rate: Decimal,
    allow_zero_hours: bool = False,
) -> None:
    """Strictly validate cost, hours, margin, and tax domain bounds."""
    if estimated_hours < _ZERO or (not allow_zero_hours and estimated_hours == _ZERO):
        raise ValueError("estimated_hours deve ser maior que zero")
    if hourly_cost <= _ZERO:
        raise ValueError("hourly_cost deve ser maior que zero")
    if additional_costs < _ZERO:
        raise ValueError("additional_costs não pode ser negativo")
    if margin_rate < _ZERO or margin_rate >= _ONE:
        raise ValueError("margin_rate deve estar em [0, 1)")
    if proportional_tax_rate < _ZERO or proportional_tax_rate >= _ONE:
        raise ValueError("proportional_tax_rate deve estar em [0, 1)")
    if margin_rate + proportional_tax_rate >= _ONE:
        raise ValueError("margin_rate + proportional_tax_rate deve ser menor que 1")


def compute_sustainable_minimum(
    estimated_hours: Decimal | int | float | str,
    hourly_cost: Decimal | int | float | str,
    additional_costs: Decimal | int | float | str,
    margin_rate: Decimal | int | float | str,
    proportional_tax_rate: Decimal | int | float | str,
    *,
    allow_zero_hours: bool = False,
) -> tuple[Decimal, Decimal]:
    """Compute exact (cost, minimum_sustainable_price) using Decimal arithmetic.

    cost = estimated_hours * hourly_cost + additional_costs
    minimum_price = cost / (1 - margin_rate - proportional_tax_rate)
    """
    hrs = _d(estimated_hours)
    rate = _d(hourly_cost)
    add = _d(additional_costs)
    margin = _d(margin_rate)
    tax = _d(proportional_tax_rate)
    validate_monetary_inputs(
        estimated_hours=hrs,
        hourly_cost=rate,
        additional_costs=add,
        margin_rate=margin,
        proportional_tax_rate=tax,
        allow_zero_hours=allow_zero_hours,
    )
    cost = _q2(hrs * rate + add)
    if cost == _ZERO:
        return _ZERO, _ZERO
    denominator = _ONE - margin - tax
    min_price = _q2(cost / denominator)
    return cost, min_price


class ServicePricingOverride(BaseContract):
    """Optional operator-supplied cost/price overrides for a specific catalog service."""

    estimated_hours: Decimal | None = None
    monthly_maintenance_hours: Decimal | None = None
    additional_costs_brl: Decimal | None = None
    monthly_infra_brl: Decimal | None = None
    override_implementation_brl: Decimal | None = None
    override_monthly_brl: Decimal | None = None


class CommercialPricingConfig(BaseContract):
    """Explicit commercial cost parameters; missing required values trigger pending_configuration."""

    hourly_cost_brl: Decimal | None = None
    target_margin_rate: Decimal | None = None
    proportional_tax_rate: Decimal | None = None
    expenses_brl: Decimal = _ZERO
    setup_infra_brl: Decimal = _ZERO
    monthly_infra_brl: Decimal = _ZERO
    integration_unit_cost_brl: Decimal = _ZERO
    commercial_band_low_multiplier: Decimal = Decimal("1.00")
    commercial_band_high_multiplier: Decimal = Decimal("1.35")
    service_overrides: dict[str, ServicePricingOverride] = Field(default_factory=dict)

    def missing_required_fields(self) -> list[str]:
        missing: list[str] = []
        if self.hourly_cost_brl is None:
            missing.append("hourly_cost_brl")
        if self.target_margin_rate is None:
            missing.append("target_margin_rate")
        if self.proportional_tax_rate is None:
            missing.append("proportional_tax_rate")
        return missing

    def validate_config(self) -> None:
        if self.expenses_brl < _ZERO:
            raise ValueError("expenses_brl não pode ser negativo")
        if self.setup_infra_brl < _ZERO:
            raise ValueError("setup_infra_brl não pode ser negativo")
        if self.monthly_infra_brl < _ZERO:
            raise ValueError("monthly_infra_brl não pode ser negativo")
        if self.integration_unit_cost_brl < _ZERO:
            raise ValueError("integration_unit_cost_brl não pode ser negativo")
        if self.commercial_band_low_multiplier < _ONE:
            raise ValueError("commercial_band_low_multiplier deve ser >= 1.0")
        if self.commercial_band_high_multiplier < self.commercial_band_low_multiplier:
            raise ValueError("commercial_band_high_multiplier deve ser >= commercial_band_low_multiplier")


class PricingEstimate(BaseContract):
    """Pricing breakdown for one qualified opportunity."""

    service_id: str
    service_name: str
    status: PricingStatus
    scope_tier: ScopeTier = "lean"
    estimated_hours: Decimal | None = None
    monthly_maintenance_hours: Decimal | None = None
    estimated_cost_brl: Decimal | None = None
    minimum_sustainable_price_brl: Decimal | None = None
    suggested_range_min_brl: Decimal | None = None
    suggested_range_max_brl: Decimal | None = None
    implementation_brl: Decimal | None = None
    monthly_fee_brl: Decimal | None = None
    estimated_margin_brl: Decimal | None = None
    estimated_margin_rate: Decimal | None = None
    contract_12m_potential_brl: Decimal | None = None
    calculated_fields: list[str] = Field(default_factory=list)
    estimated_fields: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    pricing_confidence: float = Field(default=0.0, ge=0.0, le=100.0)
    pending_information: list[str] = Field(default_factory=list)


class PricingReport(BaseContract):
    """Aggregated S7 pricing output attached to the SPECTOR dossier."""

    entity_id: str
    session_id: str | None = None
    status: PricingStatus
    primary_estimate: PricingEstimate | None = None
    estimates: list[PricingEstimate] = Field(default_factory=list)
    pricing_confidence: float = Field(default=0.0, ge=0.0, le=100.0)
    pending_information: list[str] = Field(default_factory=list)
    llm_tokens_used: int = 0


def _select_scope_tier(economic: EconomicIntelligence | None) -> tuple[ScopeTier, Decimal, str]:
    """Select solution scope tier from confirmed structure — NEVER an arbitrary wealth markup."""
    if economic is None:
        return "lean", Decimal("0.20"), "Escopo enxuto adotado (perfil econômico desconhecido)."
    size = (economic.company_size or "").strip().upper()
    partners = economic.partners_count or 0
    if any(tok in size for tok in ("GRANDE", "DEMAIS", "S/A", "SA")) or partners >= 4:
        return "expanded", Decimal("0.75"), "Escopo expandido dimensionado pela estrutura societária/porte informado."
    if "EPP" in size or "MEDIO" in size or "MÉDIO" in size or partners >= 2:
        return "standard", Decimal("0.50"), "Escopo padrão dimensionado pelo porte/estrutura informada."
    return "lean", Decimal("0.20"), "Escopo enxuto dimensionado (ME/baixo porte ou não confirmado)."


def _interpolate_hours(hours_range: tuple[float, float], position: Decimal) -> Decimal:
    low = _d(hours_range[0])
    high = _d(hours_range[1])
    if high < low:
        low, high = high, low
    return _q2(low + (high - low) * position)


class PricingEngine:
    """Deterministic Decimal pricing calculator using catalog hours + operator cost config."""

    def __init__(self, *, catalog: ServiceCatalogRegistry | None = None) -> None:
        self.catalog = catalog or ServiceCatalogRegistry()

    def _pending_estimate(
        self,
        opp: QualifiedOpportunity,
        missing: list[str],
    ) -> PricingEstimate:
        return PricingEstimate(
            service_id=opp.service_id,
            service_name=opp.service_name,
            status="pending_configuration",
            pending_information=list(missing),
            assumptions=[
                "Precificação pendente de configuração real de custos, margem e tributos.",
                "Nenhum valor comercial padrão foi inventado.",
            ],
            pricing_confidence=0.0,
        )

    def price_opportunity(
        self,
        opp: QualifiedOpportunity,
        *,
        economic: EconomicIntelligence | None = None,
        config: CommercialPricingConfig | None = None,
        integrations_count: int = 0,
    ) -> PricingEstimate:
        if config is None:
            return self._pending_estimate(
                opp,
                ["hourly_cost_brl", "target_margin_rate", "proportional_tax_rate"],
            )
        missing = config.missing_required_fields()
        if missing:
            return self._pending_estimate(opp, missing)

        config.validate_config()
        if integrations_count < 0:
            raise ValueError("integrations_count não pode ser negativo")

        spec: DeclarativeServiceSpec | None = self.catalog.get(opp.service_id)
        if spec is None:
            return self._pending_estimate(opp, [f"service_catalog:{opp.service_id}"])

        assert config.hourly_cost_brl is not None
        assert config.target_margin_rate is not None
        assert config.proportional_tax_rate is not None

        hourly_cost = _d(config.hourly_cost_brl)
        margin_rate = _d(config.target_margin_rate)
        tax_rate = _d(config.proportional_tax_rate)
        override = config.service_overrides.get(opp.service_id)

        scope_tier, tier_pos, tier_note = _select_scope_tier(economic)
        estimated_fields: list[str] = []
        calculated_fields: list[str] = [
            "estimated_cost_brl",
            "minimum_sustainable_price_brl",
            "suggested_range_min_brl",
            "suggested_range_max_brl",
            "estimated_margin_brl",
            "estimated_margin_rate",
            "contract_12m_potential_brl",
        ]

        if override is not None and override.estimated_hours is not None:
            est_hours = _q2(_d(override.estimated_hours))
            calculated_fields.append("estimated_hours")
        else:
            est_hours = _interpolate_hours(spec.implementation_hours_range, tier_pos)
            estimated_fields.append("estimated_hours")

        if override is not None and override.monthly_maintenance_hours is not None:
            maint_hours = _q2(_d(override.monthly_maintenance_hours))
            calculated_fields.append("monthly_maintenance_hours")
        else:
            maint_hours = _interpolate_hours(spec.monthly_maintenance_hours_range, tier_pos)
            estimated_fields.append("monthly_maintenance_hours")

        extra_override_cost = _d(override.additional_costs_brl) if (override and override.additional_costs_brl is not None) else _ZERO
        if extra_override_cost < _ZERO:
            raise ValueError("additional_costs_brl não pode ser negativo")
        setup_additional = _q2(
            _d(config.expenses_brl)
            + _d(config.setup_infra_brl)
            + _d(config.integration_unit_cost_brl) * Decimal(integrations_count)
            + extra_override_cost
        )

        cost, min_price = compute_sustainable_minimum(
            est_hours,
            hourly_cost,
            setup_additional,
            margin_rate,
            tax_rate,
        )

        range_min = max(min_price, _q2(min_price * _d(config.commercial_band_low_multiplier)))
        range_max = _q2(min_price * _d(config.commercial_band_high_multiplier))

        if override is not None and override.override_implementation_brl is not None:
            implementation_brl = _q2(_d(override.override_implementation_brl))
            if implementation_brl < min_price:
                raise ValueError(
                    f"Preço abaixo do mínimo sustentável: {implementation_brl} < {min_price}"
                )
        else:
            implementation_brl = range_min

        # Monthly maintenance recurring pricing
        monthly_infra = _d(override.monthly_infra_brl) if (override and override.monthly_infra_brl is not None) else _d(config.monthly_infra_brl)
        if monthly_infra < _ZERO:
            raise ValueError("monthly_infra_brl não pode ser negativo")
        _, monthly_min_price = compute_sustainable_minimum(
            maint_hours,
            hourly_cost,
            monthly_infra,
            margin_rate,
            tax_rate,
            allow_zero_hours=True,
        )
        if override is not None and override.override_monthly_brl is not None:
            monthly_fee_brl = _q2(_d(override.override_monthly_brl))
            if monthly_fee_brl < monthly_min_price:
                raise ValueError(
                    f"Mensalidade abaixo do mínimo sustentável: {monthly_fee_brl} < {monthly_min_price}"
                )
        else:
            monthly_fee_brl = monthly_min_price

        net_impl = implementation_brl * (_ONE - tax_rate)
        est_margin_brl = _q2(net_impl - cost)
        est_margin_rate = (est_margin_brl / implementation_brl).quantize(_FOUR_DP, rounding=ROUND_HALF_UP) if implementation_brl > _ZERO else _ZERO
        contract_12m = _q2(implementation_brl + _TWELVE * monthly_fee_brl)

        # Pricing confidence reflects explicit overrides + economic context certainty (never inflated)
        pending_info: list[str] = []
        base_conf = 55.0
        if override is not None and override.estimated_hours is not None:
            base_conf += 20.0
        else:
            pending_info.append("confirmar horas reais em descoberta técnica")
        if economic is None or economic.economic_certainty < 0.45:
            pending_info.append("confirmar estrutura/volume operacional do cliente")
        else:
            base_conf += 15.0
        if economic is None or economic.annual_revenue_status == "unknown":
            pending_info.append("faturamento anual não confirmado")
        elif economic.annual_revenue_status == "verified":
            base_conf += 10.0

        pricing_status: PricingStatus = "calculated" if (override and override.estimated_hours is not None) else "estimated"
        assumptions = [
            tier_note,
            "Perfil econômico ajusta apenas o dimensionamento de escopo, sem sobrepreço arbitrário.",
            f"Fórmula: preço_mínimo = custo ({cost}) / (1 - margem ({margin_rate}) - tributos ({tax_rate})).",
        ]

        return PricingEstimate(
            service_id=opp.service_id,
            service_name=opp.service_name,
            status=pricing_status,
            scope_tier=scope_tier,
            estimated_hours=est_hours,
            monthly_maintenance_hours=maint_hours,
            estimated_cost_brl=cost,
            minimum_sustainable_price_brl=min_price,
            suggested_range_min_brl=range_min,
            suggested_range_max_brl=range_max,
            implementation_brl=implementation_brl,
            monthly_fee_brl=monthly_fee_brl,
            estimated_margin_brl=est_margin_brl,
            estimated_margin_rate=est_margin_rate,
            contract_12m_potential_brl=contract_12m,
            calculated_fields=calculated_fields,
            estimated_fields=estimated_fields,
            assumptions=assumptions,
            pricing_confidence=round(min(100.0, base_conf), 1),
            pending_information=pending_info,
        )

    def price_report(
        self,
        opportunity_report: QualifiedOpportunityReport,
        *,
        economic: EconomicIntelligence | None = None,
        config: CommercialPricingConfig | None = None,
    ) -> PricingReport:
        if not opportunity_report.opportunities:
            return PricingReport(
                entity_id=opportunity_report.entity_id,
                session_id=opportunity_report.session_id,
                status="pending_configuration" if (config is None or config.missing_required_fields()) else "estimated",
                primary_estimate=None,
                estimates=[],
                pricing_confidence=0.0,
                pending_information=["nenhuma oportunidade qualificada para precificar"],
                llm_tokens_used=0,
            )

        estimates = [
            self.price_opportunity(opp, economic=economic, config=config)
            for opp in opportunity_report.opportunities
        ]
        primary = estimates[0]
        return PricingReport(
            entity_id=opportunity_report.entity_id,
            session_id=opportunity_report.session_id,
            status=primary.status,
            primary_estimate=primary,
            estimates=estimates,
            pricing_confidence=primary.pricing_confidence,
            pending_information=list(primary.pending_information),
            llm_tokens_used=0,
        )

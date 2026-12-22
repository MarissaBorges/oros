"""Declarative, extensible Service Catalog for SPECTOR Opportunity & Pricing Intelligence."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from backend.contracts.common import BaseContract


DEFAULT_OUT_OF_SCOPE_ITEMS: tuple[str, ...] = (
    "Hardware, equipamentos físicos, servidores locais ou infraestrutura predial/elétrica",
    "Logística física, transporte, frete, entrega ou operação presencial",
    "Gestão de tráfego pago, compra de mídia/anúncios, social media ou produção de conteúdo",
    "Assessoria contábil, fiscal, jurídica ou financeira",
    "Mão de obra operacional ou atendimento humano terceirizado fora de software e automação",
)


class DeclarativeServiceSpec(BaseContract):
    """Single source of truth describing a service offered by the portfolio."""

    service_id: str = Field(min_length=1, max_length=80)
    enabled: bool = True
    name: str = Field(min_length=1, max_length=120)
    description: str
    category: str
    pain_keys: list[str] = Field(default_factory=list)
    digital_triggers: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    complexity_factors: dict[str, float] = Field(default_factory=dict)
    implementation_hours_range: tuple[float, float]
    monthly_maintenance_hours_range: tuple[float, float] = (0.0, 0.0)
    default_delivery_weeks: tuple[int, int] = (2, 6)
    consolidates_with: list[str] = Field(default_factory=list)


DEFAULT_SERVICE_CATALOG: tuple[DeclarativeServiceSpec, ...] = (
    DeclarativeServiceSpec(
        service_id="web_development",
        name="Desenvolvimento Web",
        description="Criação ou reestruturação de site institucional/landing page responsiva, HTTPS e focada em conversão.",
        category="web",
        pain_keys=["broken_digital_experience"],
        digital_triggers=["missing_website", "missing_https", "missing_digital_capture"],
        requirements=[
            "Domínio próprio e acesso ao DNS",
            "Identidade visual, textos institucionais e serviços",
            "Definição do canal oficial de conversão (formulário/WhatsApp)",
        ],
        limitations=[
            "Não inclui produção de fotos/vídeos presenciais ou gestão de mídia paga",
            "Depende de aprovação de conteúdo pelo cliente para cumprir prazo",
        ],
        complexity_factors={"multi_language": 0.25, "cms_custom": 0.30, "integrations": 0.20},
        implementation_hours_range=(32.0, 96.0),
        monthly_maintenance_hours_range=(4.0, 12.0),
        default_delivery_weeks=(3, 8),
    ),
    DeclarativeServiceSpec(
        service_id="ux_ui_design",
        name="UX/UI Design e Conversão",
        description="Auditoria e redesenho de experiência do usuário, responsividade móvel e fluxos de conversão.",
        category="design",
        pain_keys=["broken_digital_experience"],
        digital_triggers=["poor_responsiveness", "missing_digital_capture"],
        requirements=[
            "Acesso às métricas atuais de uso/analytics quando existentes",
            "Validação das jornadas prioritárias do cliente",
        ],
        limitations=[
            "Não inclui implementação frontend completa sem pacote de Desenvolvimento Web",
            "Ganho de conversão depende também de tráfego e oferta comercial",
        ],
        complexity_factors={"design_system": 0.35, "multi_persona": 0.20, "usability_tests": 0.25},
        implementation_hours_range=(24.0, 72.0),
        monthly_maintenance_hours_range=(2.0, 8.0),
        default_delivery_weeks=(2, 6),
    ),
    DeclarativeServiceSpec(
        service_id="ai_agents",
        name="Agentes de IA para Atendimento e Qualificação",
        description="Assistente conversacional para triagem, respostas frequentes, qualificação de leads e transbordo humano.",
        category="ai",
        pain_keys=["slow_response_support", "poor_communication_followup"],
        digital_triggers=["missing_automated_support"],
        requirements=[
            "Base de conhecimento atualizada (FAQ, preços/políticas permitidas, horários)",
            "Canal oficial autorizado (WhatsApp Business API, webchat ou Instagram API)",
            "Equipe definida para atendimento de exceções e transbordo",
        ],
        limitations=[
            "Exige supervisão inicial e governança para evitar respostas indevidas",
            "Custos de tokens/provedor externo são variáveis e separados da manutenção",
        ],
        complexity_factors={"integrations": 0.30, "multi_channel": 0.25, "rag_knowledge_base": 0.20},
        implementation_hours_range=(40.0, 120.0),
        monthly_maintenance_hours_range=(8.0, 24.0),
        default_delivery_weeks=(4, 10),
        consolidates_with=["process_automation"],
    ),
    DeclarativeServiceSpec(
        service_id="process_automation",
        name="Automações de Fluxos e Lembretes",
        description="Orquestração de notificações, confirmações, lembretes automáticos e rotinas operacionais repetitivas.",
        category="automation",
        pain_keys=["poor_communication_followup", "slow_response_support"],
        digital_triggers=["missing_automated_support", "missing_digital_capture"],
        requirements=[
            "Mapeamento do processo atual e gatilhos de negócio",
            "Credenciais ou webhooks dos sistemas participantes",
        ],
        limitations=[
            "Depende da disponibilidade e limites de API de terceiros",
            "Não corrige gargalos puramente humanos ou de capacidade física",
        ],
        complexity_factors={"integrations": 0.25, "custom_workflows": 0.30, "multi_unit": 0.20},
        implementation_hours_range=(24.0, 80.0),
        monthly_maintenance_hours_range=(4.0, 16.0),
        default_delivery_weeks=(2, 6),
        consolidates_with=["ai_agents"],
    ),
    DeclarativeServiceSpec(
        service_id="crm_implementation",
        name="Implementação de CRM e Gestão Comercial",
        description="Estruturação de funil de vendas, histórico de interações, follow-up e cadências comerciais.",
        category="crm",
        pain_keys=["poor_communication_followup", "slow_response_support"],
        digital_triggers=["missing_digital_capture"],
        requirements=[
            "Definição das etapas do funil e responsáveis comerciais",
            "Saneamento básico da base atual de contatos",
        ],
        limitations=[
            "Adoção depende de treinamento e disciplina de preenchimento da equipe",
            "Licenças SaaS de CRM de terceiros são contratadas diretamente pelo cliente",
        ],
        complexity_factors={"data_migration": 0.25, "integrations": 0.25, "multi_team": 0.20},
        implementation_hours_range=(28.0, 90.0),
        monthly_maintenance_hours_range=(4.0, 14.0),
        default_delivery_weeks=(3, 7),
    ),
    DeclarativeServiceSpec(
        service_id="custom_systems",
        name="Sistemas Web Personalizados e Portal do Cliente",
        description="Aplicações sob medida para operação interna, acompanhamento de pedidos/serviços e autoatendimento.",
        category="software",
        pain_keys=["order_delivery_tracking", "broken_digital_experience"],
        digital_triggers=["missing_client_portal"],
        requirements=[
            "Especificação funcional das regras de negócio e perfis de acesso",
            "Definição de infraestrutura, backups e requisitos LGPD",
        ],
        limitations=[
            "Maior prazo e investimento inicial frente a ferramentas SaaS prontas",
            "Escopo variável conforme descoberta técnica detalhada",
        ],
        complexity_factors={"multi_unit": 0.25, "custom_workflows": 0.35, "integrations": 0.30},
        implementation_hours_range=(80.0, 260.0),
        monthly_maintenance_hours_range=(12.0, 40.0),
        default_delivery_weeks=(6, 16),
    ),
    DeclarativeServiceSpec(
        service_id="api_integrations",
        name="Integrações de Sistemas, ERPs e Pagamentos",
        description="Integração confiável entre site, CRM, ERP, gateways de pagamento, emissão fiscal e canais externos.",
        category="integrations",
        pain_keys=["billing_payment_friction", "order_delivery_tracking"],
        digital_triggers=["billing_friction"],
        requirements=[
            "Documentação e credenciais sandbox/produção das APIs alvo",
            "Regras de reconciliação, retentativa e tratamento de falhas",
        ],
        limitations=[
            "Restrições ou indisponibilidade de APIs legadas podem limitar o escopo",
            "Taxas de gateway/PSP não estão incluídas no serviço",
        ],
        complexity_factors={"legacy_erp": 0.35, "webhooks_retry": 0.20, "compliance_fiscal": 0.30},
        implementation_hours_range=(28.0, 100.0),
        monthly_maintenance_hours_range=(6.0, 18.0),
        default_delivery_weeks=(2, 8),
    ),
    DeclarativeServiceSpec(
        service_id="online_scheduling",
        name="Sistema de Agendamento e Remarcação Online",
        description="Agenda digital com disponibilidade em tempo real, autoatendimento de marcação/remarcação e confirmação.",
        category="scheduling",
        pain_keys=["no_online_booking"],
        digital_triggers=["missing_online_booking"],
        requirements=[
            "Regras de horários, profissionais/salas e política de cancelamento",
            "Integração com agenda interna existente (quando houver)",
        ],
        limitations=[
            "Exige manutenção da disponibilidade real pela recepção para evitar conflitos",
            "Não substitui confirmação em procedimentos complexos que requerem triagem",
        ],
        complexity_factors={"multi_professional": 0.25, "erp_sync": 0.25, "prepayment": 0.20},
        implementation_hours_range=(24.0, 80.0),
        monthly_maintenance_hours_range=(4.0, 12.0),
        default_delivery_weeks=(2, 6),
    ),
    DeclarativeServiceSpec(
        service_id="ecommerce_platform",
        name="E-commerce e Vendas Online",
        description="Loja virtual com catálogo, checkout, cálculo de frete, acompanhamento de pedidos e pagamentos online.",
        category="ecommerce",
        pain_keys=["order_delivery_tracking", "billing_payment_friction"],
        digital_triggers=["order_tracking_gap", "billing_friction"],
        requirements=[
            "Catálogo estruturado (SKUs, fotos, preços, pesos/dimensões)",
            "Contrato com gateway de pagamento e transportadoras/correios",
        ],
        limitations=[
            "Custos de hospedagem, plataforma e taxas de transação são externos",
            "Não inclui gestão de estoque físico ou logística de despacho",
        ],
        complexity_factors={"erp_sync": 0.30, "multi_warehouse": 0.25, "b2b_pricing": 0.30},
        implementation_hours_range=(60.0, 180.0),
        monthly_maintenance_hours_range=(8.0, 24.0),
        default_delivery_weeks=(5, 14),
    ),
    DeclarativeServiceSpec(
        service_id="seo_performance",
        name="SEO Técnico e Otimização de Performance Web",
        description="Melhoria de Core Web Vitals, tempo de carregamento, metadados, indexação e SEO técnico/local.",
        category="seo",
        pain_keys=["broken_digital_experience"],
        digital_triggers=["low_seo", "slow_performance"],
        requirements=[
            "Acesso ao código/CMS do site e Google Search Console",
            "Validação técnica da hospedagem/CDN atual",
        ],
        limitations=[
            "Resultados orgânicos não são garantidos e levam semanas/meses para maturar",
            "Não substitui produção contínua de conteúdo editorial ou autoridade externa",
        ],
        complexity_factors={"legacy_cms": 0.25, "large_catalog": 0.25, "multi_location": 0.20},
        implementation_hours_range=(18.0, 60.0),
        monthly_maintenance_hours_range=(4.0, 14.0),
        default_delivery_weeks=(2, 6),
    ),
    DeclarativeServiceSpec(
        service_id="mobile_apps",
        name="Aplicativos Mobile",
        description="Desenvolvimento de aplicativo iOS/Android para relacionamento recorrente, pedidos ou acompanhamento.",
        category="mobile",
        pain_keys=["broken_digital_experience", "order_delivery_tracking"],
        digital_triggers=["mobile_app_gap"],
        requirements=[
            "Contas de desenvolvedor Apple/Google e backend/API estruturados",
            "Validação de necessidade real frente a web app responsivo/PWA",
        ],
        limitations=[
            "Publicação sujeita a revisão e políticas das lojas Apple/Google",
            "Manutenção contínua obrigatória para atualizações de sistema operacional",
        ],
        complexity_factors={"offline_sync": 0.30, "native_hardware": 0.25, "integrations": 0.25},
        implementation_hours_range=(120.0, 360.0),
        monthly_maintenance_hours_range=(16.0, 48.0),
        default_delivery_weeks=(8, 20),
    ),
    DeclarativeServiceSpec(
        service_id="business_intelligence",
        name="Business Intelligence e Dashboards Executivos",
        description="Consolidação de dados operacionais e comerciais em dashboards com indicadores, alertas e previsibilidade.",
        category="data_bi",
        pain_keys=["order_delivery_tracking", "poor_communication_followup"],
        digital_triggers=["no_bi_visibility"],
        requirements=[
            "Acesso às fontes de dados (planilhas, banco, ERP ou CRM)",
            "Definição de KPIs e donos de cada indicador",
        ],
        limitations=[
            "Qualidade dos dashboards depende da consistência dos dados na origem",
            "Não inclui reestruturação manual de processos de lançamento de dados",
        ],
        complexity_factors={"multiple_sources": 0.30, "etl_pipeline": 0.30, "data_cleaning": 0.25},
        implementation_hours_range=(36.0, 110.0),
        monthly_maintenance_hours_range=(6.0, 18.0),
        default_delivery_weeks=(3, 9),
    ),
)


class ServiceCatalogRegistry:
    """In-memory extensible registry built from the declarative catalog."""

    def __init__(self, specs: tuple[DeclarativeServiceSpec, ...] | list[DeclarativeServiceSpec] | None = None) -> None:
        self._specs: dict[str, DeclarativeServiceSpec] = {}
        for spec in (DEFAULT_SERVICE_CATALOG if specs is None else specs):
            self.register(spec)

    def register(self, spec: DeclarativeServiceSpec) -> None:
        self._specs[spec.service_id] = spec

    def get(self, service_id: str) -> DeclarativeServiceSpec | None:
        return self._specs.get(service_id)

    def list_all(self) -> list[DeclarativeServiceSpec]:
        return list(self._specs.values())

    def match_by_pain_key(self, pain_key: str) -> list[DeclarativeServiceSpec]:
        return [spec for spec in self._specs.values() if pain_key in spec.pain_keys]

    def match_by_digital_trigger(self, trigger: str) -> list[DeclarativeServiceSpec]:
        return [spec for spec in self._specs.values() if trigger in spec.digital_triggers]

    def all_portfolio_pain_keys(self) -> set[str]:
        keys: set[str] = set()
        for spec in self._specs.values():
            keys.update(spec.pain_keys)
        return keys


def build_configured_service_catalog(
    overrides: dict[str, dict[str, Any]] | None = None,
    *,
    include_disabled: bool = False,
) -> ServiceCatalogRegistry:
    """Apply persisted SpectorConfig overrides onto DEFAULT_SERVICE_CATALOG."""
    ov_map = overrides if isinstance(overrides, dict) else {}
    specs: list[DeclarativeServiceSpec] = []
    for base in DEFAULT_SERVICE_CATALOG:
        raw_ov = ov_map.get(base.service_id)
        if isinstance(raw_ov, dict):
            updates: dict[str, Any] = {}
            if isinstance(raw_ov.get("enabled"), bool):
                updates["enabled"] = raw_ov["enabled"]
            if isinstance(raw_ov.get("name"), str) and raw_ov["name"].strip():
                updates["name"] = raw_ov["name"].strip()[:120]
            if isinstance(raw_ov.get("description"), str) and raw_ov["description"].strip():
                updates["description"] = raw_ov["description"].strip()[:600]
            if isinstance(raw_ov.get("requirements"), list):
                updates["requirements"] = [str(x).strip() for x in raw_ov["requirements"] if str(x).strip()]
            if isinstance(raw_ov.get("limitations"), list):
                updates["limitations"] = [str(x).strip() for x in raw_ov["limitations"] if str(x).strip()]
            if isinstance(raw_ov.get("pain_keys"), list):
                updates["pain_keys"] = [str(x).strip() for x in raw_ov["pain_keys"] if str(x).strip()]
            for rng_key in ("implementation_hours_range", "monthly_maintenance_hours_range"):
                raw_rng = raw_ov.get(rng_key)
                if isinstance(raw_rng, (list, tuple)) and len(raw_rng) == 2:
                    lo, hi = float(raw_rng[0]), float(raw_rng[1])
                    if 0 <= lo <= hi:
                        updates[rng_key] = (lo, hi)
            spec = base.model_copy(update=updates) if updates else base
        else:
            spec = base
        if include_disabled or spec.enabled:
            specs.append(spec)
    return ServiceCatalogRegistry(specs)

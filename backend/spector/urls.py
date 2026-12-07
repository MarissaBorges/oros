from django.urls import path

from .views import (
    campaign_activate,
    campaign_cancel,
    campaign_detail,
    campaign_events_stream,
    campaign_opportunities,
    campaign_pause,
    campaign_resume,
    campaigns_collection,
    panel_page,
    service_archive,
    service_detail,
    service_versions,
    services_collection,
    services_page,
    status,
)

urlpatterns = [
    path("status", status, name="spector-status"),
    path("services", services_collection, name="spector-services"),
    path("services/<str:service_id>", service_detail, name="spector-service-detail"),
    path("services/<str:service_id>/archive", service_archive, name="spector-service-archive"),
    path("services/<str:service_id>/versions", service_versions, name="spector-service-versions"),
    path("catalog", services_page, name="spector-catalog"),
    path("panel", panel_page, name="spector-panel"),
    path("campaigns", campaigns_collection, name="spector-campaigns"),
    path("campaigns/<str:campaign_id>", campaign_detail, name="spector-campaign-detail"),
    path("campaigns/<str:campaign_id>/activate", campaign_activate, name="spector-campaign-activate"),
    path("campaigns/<str:campaign_id>/pause", campaign_pause, name="spector-campaign-pause"),
    path("campaigns/<str:campaign_id>/resume", campaign_resume, name="spector-campaign-resume"),
    path("campaigns/<str:campaign_id>/cancel", campaign_cancel, name="spector-campaign-cancel"),
    path("campaigns/<str:campaign_id>/opportunities", campaign_opportunities, name="spector-campaign-opportunities"),
    path("campaigns/<str:campaign_id>/events", campaign_events_stream, name="spector-campaign-events"),
]

from django.urls import path

from .views import service_archive, service_detail, service_versions, services_collection, services_page, status

urlpatterns = [
    path("status", status, name="spector-status"),
    path("services", services_collection, name="spector-services"),
    path("services/<str:service_id>", service_detail, name="spector-service-detail"),
    path("services/<str:service_id>/archive", service_archive, name="spector-service-archive"),
    path("services/<str:service_id>/versions", service_versions, name="spector-service-versions"),
    path("catalog", services_page, name="spector-catalog"),
]

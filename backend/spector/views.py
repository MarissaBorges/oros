import logging

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from backend.config.config_manager import ConfigManager

logger = logging.getLogger(__name__)


@require_GET
def status(request):
    enabled = ConfigManager().load().spector.enabled
    logger.debug("Spector status requested: enabled=%s", enabled)
    return JsonResponse({"module": "spector", "enabled": enabled})

import logging

from django.contrib import admin, messages
from django.db import transaction
from django.utils.html import format_html

from .models import Building, BuildingPhoto
from .services import (
    get_ml_service_health,
    is_ml_service_healthy,
    ml_health_summary,
)
from .tasks import analyze_building_photos
from .tasks import generate_building_description as generate_description_task

logger = logging.getLogger(__name__)


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "landlord",
        "address",
        "created_at",
        "photos_analysis",
        "description_ready",
        "ml_status",
    )
    list_filter = ("landlord",)
    search_fields = ("title", "address", "landlord__username")
    actions = ("queue_ml_analysis", "regenerate_description")

    @admin.display(description="Photos analysées")
    def photos_analysis(self, obj):
        photos = obj.photos
        analyzed = photos.filter(embedding__isnull=False).count()
        return f"{analyzed}/{photos.count()}"

    @admin.display(description="Description IA", boolean=True)
    def description_ready(self, obj):
        return bool((obj.description or "").strip())

    @admin.display(description="État ML")
    def ml_status(self, obj):
        status = get_ml_service_health()
        if is_ml_service_healthy(status):
            return format_html('<span style="color:#1b7f3a">Opérationnel</span>')
        return format_html(
            '<span style="color:#b00020">{}</span>',
            ml_health_summary(status),
        )

    def _queue_tasks(
        self,
        request,
        task,
        arguments,
        success_message,
        unavailable_message,
    ):
        """File une tâche seulement quand le service ML a répondu /health."""
        try:
            status = get_ml_service_health(use_cache=False)
        except Exception as error:
            status = {"status": "unavailable", "detail": str(error)}

        if not is_ml_service_healthy(status):
            self.message_user(
                request,
                f"{unavailable_message} : {ml_health_summary(status)}.",
                messages.WARNING,
            )
            return

        queued = 0
        failed = 0
        for args, kwargs in arguments:
            try:
                task.delay(*args, **kwargs)
                queued += 1
            except Exception:
                failed += 1
                logger.exception("Could not queue %s for %s.", task.name, args)

        if queued:
            self.message_user(
                request,
                success_message.format(count=queued),
                messages.SUCCESS,
            )
        if failed:
            self.message_user(
                request,
                f"{failed} tâche(s) non planifiée(s) : file Celery/Redis indisponible.",
                messages.WARNING,
            )

    @admin.action(description="Lancer l'analyse ML via Celery/Redis")
    def queue_ml_analysis(self, request, queryset):
        building_ids = list(queryset.values_list("pk", flat=True))
        arguments = [((building_id,), {}) for building_id in building_ids]

        transaction.on_commit(
            lambda: self._queue_tasks(
                request,
                analyze_building_photos,
                arguments,
                "{count} analyse(s) ML planifiée(s) via Celery/Redis.",
                "Analyse ML non planifiée",
            )
        )

    @admin.action(description="Régénérer la description via le service ML")
    def regenerate_description(self, request, queryset):
        building_ids = list(queryset.values_list("pk", flat=True))
        arguments = [((building_id,), {"force": True}) for building_id in building_ids]

        transaction.on_commit(
            lambda: self._queue_tasks(
                request,
                generate_description_task,
                arguments,
                "{count} description(s) ML planifiée(s) via Celery/Redis.",
                "Description ML non planifiée",
            )
        )

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change:
            return

        transaction.on_commit(
            lambda: self._queue_tasks(
                request,
                analyze_building_photos,
                [((obj.pk,), {})],
                (
                    "Analyse ML et description planifiées via Celery/Redis "
                    "pour {count} annonce."
                ),
                "Annonce créée, mais analyse ML non planifiée",
            )
        )


@admin.register(BuildingPhoto)
class BuildingPhotoAdmin(admin.ModelAdmin):
    list_display = ("building", "sha256", "created_at")
    search_fields = ("sha256", "original_name")

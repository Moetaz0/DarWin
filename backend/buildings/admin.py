import logging

from django.contrib import admin, messages
from django.db import transaction

from .models import Building, BuildingPhoto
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

    @admin.action(description="Lancer l'analyse ML via Celery/Redis")
    def queue_ml_analysis(self, request, queryset):
        building_ids = list(queryset.values_list("pk", flat=True))
        queued = 0
        failed = 0

        def enqueue():
            nonlocal queued, failed
            for building_id in building_ids:
                try:
                    analyze_building_photos.delay(building_id)
                    queued += 1
                except Exception:
                    failed += 1
                    logger.exception(
                        "Could not queue ML analysis for building %s.",
                        building_id,
                    )

            if queued:
                self.message_user(
                    request,
                    f"{queued} analyse(s) ML planifiée(s) via Celery/Redis.",
                    messages.SUCCESS,
                )
            if failed:
                self.message_user(
                    request,
                    f"{failed} analyse(s) non planifiée(s) : file Celery/Redis indisponible.",
                    messages.WARNING,
                )

        transaction.on_commit(enqueue)

    @admin.action(description="Régénérer la description via le service ML")
    def regenerate_description(self, request, queryset):
        building_ids = list(queryset.values_list("pk", flat=True))
        queued = 0
        failed = 0

        def enqueue():
            nonlocal queued, failed
            for building_id in building_ids:
                try:
                    generate_description_task.delay(building_id, force=True)
                    queued += 1
                except Exception:
                    failed += 1
                    logger.exception(
                        "Could not queue description generation for building %s.",
                        building_id,
                    )

            if queued:
                self.message_user(
                    request,
                    f"{queued} description(s) ML planifiée(s) via Celery/Redis.",
                    messages.SUCCESS,
                )
            if failed:
                self.message_user(
                    request,
                    f"{failed} description(s) non planifiée(s) : file Celery/Redis indisponible.",
                    messages.WARNING,
                )

        transaction.on_commit(enqueue)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if change:
            return

        def enqueue():
            try:
                analyze_building_photos.delay(obj.pk)
                self.message_user(
                    request,
                    (
                        "Analyse ML et description planifiées via Celery/Redis "
                        "pour cette annonce."
                    ),
                    messages.SUCCESS,
                )
            except Exception:
                logger.exception(
                    "Could not queue ML analysis for newly created building %s.",
                    obj.pk,
                )
                self.message_user(
                    request,
                    (
                        "Annonce créée, mais la file Celery/Redis est indisponible. "
                        "Relancez l'action « Lancer l'analyse ML via Celery/Redis »."
                    ),
                    messages.WARNING,
                )

        transaction.on_commit(enqueue)


@admin.register(BuildingPhoto)
class BuildingPhotoAdmin(admin.ModelAdmin):
    list_display = ("building", "sha256", "created_at")
    search_fields = ("sha256", "original_name")

import logging

from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import AssistantMessage, Building
from .services import (
    ask_local_assistant,
    compose_building_description,
    ensure_photo_embedding,
    get_ml_service_health,
    is_ml_service_healthy,
    ml_health_summary,
)

logger = logging.getLogger(__name__)


class MlServiceHealthError(Exception):
    """Le service ML n'est pas apte à traiter la tâche pour le moment."""


def _require_ml_health(task, action):
    """Bloque et reprogramme la tâche si /health signale un service dégradé."""
    try:
        status = get_ml_service_health(use_cache=False)
    except Exception as error:
        status = {"status": "unavailable", "detail": str(error)}

    if is_ml_service_healthy(status):
        return None

    summary = ml_health_summary(status)
    logger.warning("ML health gate blocked %s: %s.", action, summary)
    return task.retry(
        exc=MlServiceHealthError(f"ML service is not healthy: {summary}"),
        countdown=getattr(settings, "DARWIN_ML_HEALTH_RETRY_DELAY_SECONDS", 60),
    )


def _broadcast_assistant_message(message):
    channel_layer = get_channel_layer()
    if channel_layer is None:
        logger.error("No channel layer configured for assistant conversation updates.")
        return

    event = {
        "type": "assistant.message",
        "message": {
            "id": message.pk,
            "role": message.role,
            "content": message.content,
            "status": message.status,
            "recommendations": message.recommendations,
            "created_at": message.created_at.isoformat(),
        },
    }
    try:
        async_to_sync(channel_layer.group_send)(
            f"assistant_conversation_{message.conversation_id}",
            event,
        )
    except Exception:
        logger.exception(
            "Could not publish assistant message %s to its WebSocket group.",
            message.pk,
        )


@shared_task(acks_late=True, reject_on_worker_lost=True)
def generate_assistant_reply(assistant_message_id):
    assistant_message = AssistantMessage.objects.select_related("conversation").get(
        pk=assistant_message_id,
        role=AssistantMessage.Role.ASSISTANT,
    )
    if assistant_message.status != AssistantMessage.Status.PENDING:
        return assistant_message.status

    try:
        user_message = (
            AssistantMessage.objects.filter(
                conversation=assistant_message.conversation,
                role=AssistantMessage.Role.USER,
                pk__lt=assistant_message.pk,
            )
            .order_by("-pk")
            .first()
        )
        if user_message is None:
            raise ValueError(
                f"Assistant message {assistant_message.pk} has no preceding user message."
            )

        history = list(
            AssistantMessage.objects.filter(
                conversation=assistant_message.conversation,
                pk__lt=user_message.pk,
                status=AssistantMessage.Status.COMPLETE,
            )
            .order_by("-pk")
            .values("role", "content")[:8]
        )
        history.reverse()

        result = ask_local_assistant(user_message.content, history)
        reply = result.get("reply")
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("The assistant returned an empty reply.")
        recommendations = result.get("recommendations", [])
        if not isinstance(recommendations, list):
            recommendations = []

        with transaction.atomic():
            assistant_message.content = reply.strip()
            assistant_message.status = AssistantMessage.Status.COMPLETE
            assistant_message.recommendations = recommendations[:3]
            assistant_message.save(
                update_fields=("content", "status", "recommendations")
            )
            assistant_message.conversation.updated_at = timezone.now()
            assistant_message.conversation.save(update_fields=("updated_at",))
    except Exception:
        AssistantMessage.objects.filter(pk=assistant_message.pk).update(
            status=AssistantMessage.Status.FAILED,
        )
        assistant_message.status = AssistantMessage.Status.FAILED
        _broadcast_assistant_message(assistant_message)
        logger.exception(
            "Assistant generation failed for message %s.",
            assistant_message.pk,
        )
        raise

    _broadcast_assistant_message(assistant_message)
    return assistant_message.status


def _apply_generated_description(building, force=False, language=None):
    if (building.description or "").strip() and not force:
        return False
    building.description = compose_building_description(building, language)
    building.save(update_fields=("description", "updated_at"))
    return True


@shared_task(
    bind=True,
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=2,
)
def analyze_building_photos(self, building_id):
    """Analyse les photos en attente puis complète la description du bâtiment.

    La tâche est exécutée par le worker Celery branché sur Redis. Elle reprend
    uniquement les photos sans vecteur afin d'être idempotente et de pouvoir
    être relancée depuis l'administration Django. La description n'est générée
    que si le champ est encore vide. Si le service ML est dégradé, la tâche est
    explicitement reprogrammée au lieu d'échouer photo par photo en silence.
    """
    retry = _require_ml_health(self, "building photo analysis")
    if retry is not None:
        return retry

    try:
        building = Building.objects.select_related("landlord").get(pk=building_id)
    except Building.DoesNotExist:
        logger.warning(
            "Building %s no longer exists; skipping ML analysis.",
            building_id,
        )
        return {
            "building_id": building_id,
            "status": "missing",
            "analyzed": 0,
            "failed": 0,
            "description_generated": False,
        }

    analyzed = 0
    failed = 0
    for photo in building.photos.filter(embedding__isnull=True):
        try:
            ensure_photo_embedding(photo)
        except Exception:
            failed += 1
            logger.exception(
                "ML analysis failed for photo %s of building %s.",
                photo.pk,
                building_id,
            )
            continue
        analyzed += 1

    description_generated = False
    try:
        description_generated = _apply_generated_description(building)
    except Exception:
        logger.exception(
            "Could not generate a description for building %s.",
            building_id,
        )

    summary = {
        "building_id": building_id,
        "status": "completed",
        "analyzed": analyzed,
        "failed": failed,
        "description_generated": description_generated,
    }
    logger.info(
        "ML analysis for building %s finished: %d analyzed, %d failed, "
        "description generated: %s.",
        building_id,
        analyzed,
        failed,
        description_generated,
    )
    return summary


@shared_task(
    bind=True,
    acks_late=True,
    reject_on_worker_lost=True,
    max_retries=2,
)
def generate_building_description(self, building_id, force=False, language=None):
    """Régénère explicitement la description d'un bâtiment via le service ML."""
    retry = _require_ml_health(self, "building description generation")
    if retry is not None:
        return retry

    try:
        building = Building.objects.select_related("landlord").get(pk=building_id)
    except Building.DoesNotExist:
        logger.warning(
            "Building %s no longer exists; skipping description generation.",
            building_id,
        )
        return {
            "building_id": building_id,
            "status": "missing",
            "description_generated": False,
        }

    try:
        generated = _apply_generated_description(
            building,
            force=force,
            language=language,
        )
    except Exception:
        logger.exception(
            "Could not generate a description for building %s.",
            building_id,
        )
        return {
            "building_id": building_id,
            "status": "failed",
            "description_generated": False,
        }

    return {
        "building_id": building_id,
        "status": "completed",
        "description_generated": generated,
    }

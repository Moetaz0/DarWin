import logging

from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.db import transaction
from django.utils import timezone

from .models import AssistantMessage
from .services import ask_local_assistant

logger = logging.getLogger(__name__)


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

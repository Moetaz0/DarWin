from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from config.media import stored_media_url
from .models import Message


def serialize_message(message: Message, request=None):
    return {
        "id": message.pk,
        "conversation": message.conversation_id,
        "sender": message.sender_id,
        "sender_username": message.sender.get_username(),
        "content": message.content,
        "image": (
            stored_media_url(message.image.name, request)
            if message.image
            else None
        ),
        "created_at": message.created_at.isoformat(),
    }


def broadcast_message(message: Message, request=None):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        f"conversation_{message.conversation_id}",
        {
            "type": "chat.message",
            "message": serialize_message(message, request),
        },
    )

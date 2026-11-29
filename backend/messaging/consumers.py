from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from django.db.models import Q

from .models import Conversation, Message, UserBlock
from .services import serialize_message


def _user_can_access_conversation(user_id, conversation_id):
    conversation = Conversation.objects.filter(
        pk=conversation_id,
        participants__id=user_id,
        status=Conversation.Status.ACCEPTED,
    ).first()
    if not conversation:
        return False
    return not UserBlock.objects.filter(
        Q(blocker_id=user_id, blocked__in=conversation.participants.values("id"))
        | Q(blocked_id=user_id, blocker__in=conversation.participants.values("id"))
    ).exists()


user_can_access_conversation = database_sync_to_async(
    _user_can_access_conversation
)


@database_sync_to_async
def save_message(conversation_id, sender, content):
    if not _user_can_access_conversation(sender.pk, conversation_id):
        return None
    message = Message.objects.create(
        conversation_id=conversation_id,
        sender=sender,
        content=content,
    )
    return serialize_message(message)


class ConversationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        self.conversation_id = int(self.scope["url_route"]["kwargs"]["conversation_id"])
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close(code=4401)
            return
        if not await user_can_access_conversation(user.pk, self.conversation_id):
            await self.close(code=4403)
            return

        self.group_name = f"conversation_{self.conversation_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        group_name = getattr(self, "group_name", None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict) or content.get("type") != "message":
            await self.send_json({"type": "error", "detail": "Expected a message event."})
            return

        text = content.get("content")
        if not isinstance(text, str) or not text.strip() or len(text) > 5000:
            await self.send_json(
                {
                    "type": "error",
                    "detail": "Message content must contain 1 to 5000 characters.",
                }
            )
            return

        message = await save_message(
            self.conversation_id,
            self.scope["user"],
            text.strip(),
        )
        if message is None:
            await self.close(code=4403)
            return
        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "chat.message",
                "message": message,
            },
        )

    async def chat_message(self, event):
        if not await user_can_access_conversation(
            self.scope["user"].pk,
            self.conversation_id,
        ):
            await self.close(code=4403)
            return
        await self.send_json({"type": "message", **event["message"]})

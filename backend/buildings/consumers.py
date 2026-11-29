from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from .models import AssistantConversation


@database_sync_to_async
def user_owns_assistant_conversation(user_id, conversation_id):
    return AssistantConversation.objects.filter(
        pk=conversation_id,
        owner_id=user_id,
    ).exists()


class AssistantConversationConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope["user"]
        if not user.is_authenticated:
            await self.close(code=4401)
            return

        self.conversation_id = int(
            self.scope["url_route"]["kwargs"]["conversation_id"]
        )
        if not await user_owns_assistant_conversation(
            user.pk,
            self.conversation_id,
        ):
            await self.close(code=4403)
            return

        self.group_name = f"assistant_conversation_{self.conversation_id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        group_name = getattr(self, "group_name", None)
        if group_name:
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        await self.send_json(
            {
                "type": "error",
                "detail": "Assistant messages must be submitted through the API.",
            }
        )

    async def assistant_message(self, event):
        await self.send_json({"type": "message", **event["message"]})

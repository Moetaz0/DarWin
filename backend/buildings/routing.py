from django.urls import path

from .consumers import AssistantConversationConsumer

websocket_urlpatterns = [
    path(
        "ws/assistant/<int:conversation_id>/",
        AssistantConversationConsumer.as_asgi(),
        name="assistant-conversation-websocket",
    ),
]

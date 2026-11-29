from django.urls import path

from .views import (
    AssistantChatView,
    AssistantConversationListCreateView,
    AssistantConversationMessagesView,
    AssistantConversationDetailView,
    BuildingViewSet,
    RoomDescriptionView,
    SimilarHomesForPhotoView,
    SimilarHomesUploadView,
)


building_list = BuildingViewSet.as_view(
    {
        "get": "list",
        "post": "create",
    }
)
building_detail = BuildingViewSet.as_view(
    {
        "get": "retrieve",
        "put": "update",
        "patch": "partial_update",
        "delete": "destroy",
    }
)

urlpatterns = [
    path("buildings/", building_list, name="building-list"),
    path("buildings/similar/", SimilarHomesUploadView.as_view(), name="similar-buildings-upload"),
    path("assistant/chat/", AssistantChatView.as_view(), name="assistant-chat"),
    path(
        "assistant/conversations/",
        AssistantConversationListCreateView.as_view(),
        name="assistant-conversation-list",
    ),
    path(
        "assistant/conversations/<int:conversation_id>/messages/",
        AssistantConversationMessagesView.as_view(),
        name="assistant-conversation-messages",
    ),
    path(
        "assistant/conversations/<int:conversation_id>/",
        AssistantConversationDetailView.as_view(),
        name="assistant-conversation-detail",
    ),
    path(
        "assistant/describe-room/",
        RoomDescriptionView.as_view(),
        name="assistant-describe-room",
    ),
    path("buildings/<int:pk>/", building_detail, name="building-detail"),
    path(
        "building-photos/<int:photo_id>/similar/",
        SimilarHomesForPhotoView.as_view(),
        name="similar-buildings-for-photo",
    ),
]

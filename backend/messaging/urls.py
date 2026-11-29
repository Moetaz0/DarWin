from django.urls import path

from .views import (
    ConversationListCreateView,
    ConversationMessagesView,
    ConversationReadView,
    ConversationRequestResponseView,
    UserBlockListView,
    UserBlockView,
    UserReportCreateView,
)

urlpatterns = [
    path(
        "conversations/",
        ConversationListCreateView.as_view(),
        name="conversation-list",
    ),
    path(
        "conversations/<int:conversation_id>/messages/",
        ConversationMessagesView.as_view(),
        name="conversation-messages",
    ),
    path(
        "conversations/<int:conversation_id>/read/",
        ConversationReadView.as_view(),
        name="conversation-read",
    ),
    path(
        "conversations/<int:conversation_id>/respond/",
        ConversationRequestResponseView.as_view(),
        name="conversation-request-response",
    ),
    path("users/blocked/", UserBlockListView.as_view(), name="blocked-user-list"),
    path("users/<int:user_id>/block/", UserBlockView.as_view(), name="user-block"),
    path(
        "users/<int:user_id>/report/",
        UserReportCreateView.as_view(),
        name="user-report",
    ),
]

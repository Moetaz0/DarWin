from django.shortcuts import get_object_or_404
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Value
from django.db.models.functions import Coalesce
from django.db import transaction
from django.utils import timezone
from datetime import datetime
from rest_framework.exceptions import PermissionDenied
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from users.models import User

from .models import Conversation, ConversationReadState, Message, UserBlock
from .serializers import (
    ConversationSerializer,
    MessageSerializer,
    UserReportSerializer,
)
from .services import broadcast_message


class ConversationListCreateView(generics.ListCreateAPIView):
    serializer_class = ConversationSerializer
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    def get_queryset(self):
        user = self.request.user
        latest_message = Message.objects.filter(
            conversation_id=OuterRef("pk")
        ).order_by("-created_at", "-pk")
        read_at = ConversationReadState.objects.filter(
            conversation_id=OuterRef(OuterRef("pk")),
            user=user,
        ).values("last_read_at")[:1]
        unread_messages = (
            Message.objects.filter(
                conversation_id=OuterRef("pk"),
                conversation__status=Conversation.Status.ACCEPTED,
                created_at__gt=Coalesce(
                    Subquery(read_at),
                    Value(
                        timezone.make_aware(datetime(1970, 1, 1)),
                    ),
                ),
            )
            .exclude(sender=user)
            .order_by()
            .values("conversation_id")
            .annotate(total=Count("pk"))
            .values("total")
        )
        return (
            Conversation.objects.filter(participants=self.request.user)
            .prefetch_related("participants")
            .annotate(
                unread_count=Coalesce(
                    Subquery(unread_messages, output_field=IntegerField()),
                    Value(0),
                ),
                last_message_id=Subquery(latest_message.values("pk")[:1]),
                last_message_sender=Subquery(latest_message.values("sender_id")[:1]),
                last_message_content=Subquery(latest_message.values("content")[:1]),
                last_message_image=Subquery(latest_message.values("image")[:1]),
                last_message_created_at=Subquery(
                    latest_message.values("created_at")[:1]
                ),
            )
            .distinct()
        )


class ConversationMessagesView(generics.ListCreateAPIView):
    serializer_class = MessageSerializer
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    def get_conversation(self):
        conversation = get_object_or_404(
            Conversation.objects.filter(participants=self.request.user),
            pk=self.kwargs["conversation_id"],
        )
        if conversation.status != Conversation.Status.ACCEPTED:
            raise PermissionDenied(
                {"detail": "Messaging is unavailable until the request is accepted."}
            )
        if UserBlock.objects.filter(
            Q(blocker=self.request.user, blocked__in=conversation.participants.all())
            | Q(blocked=self.request.user, blocker__in=conversation.participants.all())
        ).exists():
            raise PermissionDenied(
                {"detail": "Messaging is unavailable because a user is blocked."}
            )
        return conversation

    def get_queryset(self):
        return (
            Message.objects.filter(conversation=self.get_conversation())
            .select_related("sender")
            .order_by("created_at", "pk")
        )

    def perform_create(self, serializer):
        message = serializer.save(
            conversation=self.get_conversation(),
            sender=self.request.user,
            content=serializer.validated_data.get("content", ""),
        )
        broadcast_message(message, self.request)


class ConversationReadView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation.objects.filter(participants=request.user),
            pk=conversation_id,
            status=Conversation.Status.ACCEPTED,
        )
        ConversationReadState.objects.update_or_create(
            conversation=conversation,
            user=request.user,
            defaults={"last_read_at": timezone.now()},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConversationRequestResponseView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    @transaction.atomic
    def post(self, request, conversation_id):
        conversation = get_object_or_404(
            Conversation.objects.select_for_update().filter(
                participants=request.user
            ),
            pk=conversation_id,
        )
        if conversation.created_by_id == request.user.pk:
            return Response(
                {"detail": "Only the recipient can respond to this request."},
                status=status.HTTP_403_FORBIDDEN,
            )
        if conversation.status != Conversation.Status.PENDING:
            return Response(
                {"detail": "This request has already been answered."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        requester = conversation.created_by
        if UserBlock.objects.filter(
            Q(blocker=request.user, blocked=requester)
            | Q(blocker=requester, blocked=request.user)
        ).exists():
            return Response(
                {"detail": "This request is blocked."},
                status=status.HTTP_403_FORBIDDEN,
            )
        action = request.data.get("action")
        if action not in {"accept", "decline"}:
            return Response(
                {"action": "Choose 'accept' or 'decline'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if action == "accept":
            conversation.status = Conversation.Status.ACCEPTED
            conversation.save(update_fields=("status",))
        else:
            conversation.status = Conversation.Status.DECLINED
            conversation.save(update_fields=("status",))
            UserBlock.objects.get_or_create(blocker=request.user, blocked=requester)

        return Response(
            {"id": conversation.pk, "status": conversation.status},
            status=status.HTTP_200_OK,
        )


class UserBlockView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    def post(self, request, user_id):
        blocked_user = get_object_or_404(User, pk=user_id)
        if blocked_user == request.user:
            return Response(
                {"detail": "You cannot block yourself."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        UserBlock.objects.get_or_create(blocker=request.user, blocked=blocked_user)
        Conversation.objects.filter(
            participants=request.user,
            status=Conversation.Status.PENDING,
        ).filter(participants=blocked_user).update(status=Conversation.Status.DECLINED)
        return Response({"detail": "User blocked."}, status=status.HTTP_200_OK)

    def delete(self, request, user_id):
        blocked_user = get_object_or_404(User, pk=user_id)
        if blocked_user == request.user:
            return Response(
                {"detail": "You cannot unblock yourself."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        UserBlock.objects.filter(
            blocker=request.user,
            blocked=blocked_user,
        ).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserBlockListView(generics.ListAPIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

    def list(self, request, *args, **kwargs):
        blocks = UserBlock.objects.filter(blocker=request.user).select_related("blocked")
        return Response(
            [
                {
                    "user_id": block.blocked_id,
                    "username": block.blocked.get_username(),
                    "created_at": block.created_at,
                }
                for block in blocks
            ]
        )


class UserReportCreateView(generics.CreateAPIView):
    serializer_class = UserReportSerializer
    authentication_classes = (JWTAuthentication,)
    permission_classes = (permissions.IsAuthenticated,)

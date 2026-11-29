from rest_framework import serializers
from django.db.models import Count, Q
from django.db import transaction

from config.media import stored_media_url
from users.models import User

from .models import Conversation, Message, UserBlock, UserReport


class ConversationSerializer(serializers.ModelSerializer):
    participants = serializers.PrimaryKeyRelatedField(many=True, read_only=True)
    participant_profiles = serializers.SerializerMethodField()
    unread_count = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    participant_ids = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=User.objects.filter(is_active=True),
        write_only=True,
    )
    initial_message = serializers.CharField(
        max_length=1000,
        write_only=True,
        required=True,
        allow_blank=False,
    )
    created_by = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Conversation
        fields = (
            "id",
            "title",
            "request_message",
            "status",
            "participants",
            "participant_profiles",
            "unread_count",
            "last_message",
            "participant_ids",
            "initial_message",
            "created_by",
            "created_at",
        )
        read_only_fields = (
            "id",
            "request_message",
            "status",
            "participants",
            "created_by",
            "created_at",
        )

    def get_participant_profiles(self, conversation):
        request = self.context.get("request")
        return [
            {
                "id": participant.pk,
                "username": participant.get_username(),
                "avatar": (
                    stored_media_url(participant.avatar.name, request)
                    if participant.avatar
                    else None
                ),
            }
            for participant in conversation.participants.all()
        ]

    def get_unread_count(self, conversation):
        return getattr(conversation, "unread_count", 0)

    def get_last_message(self, conversation):
        message_id = getattr(conversation, "last_message_id", None)
        if message_id is None:
            return None

        image_name = getattr(conversation, "last_message_image", None)
        request = self.context.get("request")
        return {
            "id": message_id,
            "sender": conversation.last_message_sender,
            "content": conversation.last_message_content,
            "image": (
                stored_media_url(image_name, request)
                if image_name
                else None
            ),
            "created_at": serializers.DateTimeField().to_representation(
                conversation.last_message_created_at
            ),
        }

    def validate_participant_ids(self, participants):
        if not participants:
            raise serializers.ValidationError(
                "A chat request must have exactly one recipient."
            )
        if len(participants) != 1:
            raise serializers.ValidationError(
                "Chat requests can only be sent to one recipient."
            )
        if self.context["request"].user in participants:
            raise serializers.ValidationError(
                "Do not include yourself; you are added automatically."
            )
        if len({participant.pk for participant in participants}) != len(participants):
            raise serializers.ValidationError("Participants must be unique.")
        return participants

    @transaction.atomic
    def create(self, validated_data):
        participants = validated_data.pop("participant_ids")
        request_message = validated_data.pop("initial_message", "").strip()
        requester = self.context["request"].user
        recipient = participants[0]
        if UserBlock.objects.filter(
            Q(blocker=requester, blocked=recipient)
            | Q(blocker=recipient, blocked=requester)
        ).exists():
            raise serializers.ValidationError(
                {"participant_ids": "Chat requests are not allowed between these users."}
            )
        existing = Conversation.objects.annotate(
            participant_count=Count("participants", distinct=True)
        ).filter(
            participant_count=2,
            participants__id__in=(requester.pk, recipient.pk),
        )
        if existing.filter(
            created_by=requester,
            status=Conversation.Status.DECLINED,
            participants__id=recipient.pk,
        ).exists():
            raise serializers.ValidationError(
                {"participant_ids": "This user declined a previous request."}
            )
        if existing.filter(
            status__in=(Conversation.Status.PENDING, Conversation.Status.ACCEPTED),
            participants__id=requester.pk,
        ).filter(participants__id=recipient.pk).exists():
            raise serializers.ValidationError(
                {"participant_ids": "A chat request or conversation already exists."}
            )
        conversation = Conversation.objects.create(
            created_by=requester,
            status=Conversation.Status.PENDING,
            request_message=request_message,
            **validated_data,
        )
        conversation.participants.add(requester, recipient)
        initial_message = Message.objects.create(
            conversation=conversation,
            sender=requester,
            content=request_message,
        )
        Message.objects.filter(pk=initial_message.pk).update(
            created_at=conversation.created_at,
        )
        return conversation


class MessageSerializer(serializers.ModelSerializer):
    sender = serializers.PrimaryKeyRelatedField(read_only=True)
    image = serializers.ImageField(required=False, allow_null=True)

    class Meta:
        model = Message
        fields = ("id", "conversation", "sender", "content", "image", "created_at")
        read_only_fields = ("id", "conversation", "sender", "created_at")
        extra_kwargs = {"content": {"required": False, "allow_blank": True}}

    def validate_image(self, image):
        if image and image.size > 5 * 1024 * 1024:
            raise serializers.ValidationError("Images must be 5 MB or smaller.")
        if image and image.image.format not in {"JPEG", "PNG", "GIF", "WEBP"}:
            raise serializers.ValidationError(
                "Choose a JPEG, PNG, GIF, or WEBP image."
            )
        return image

    def validate(self, attrs):
        content = attrs.get("content", "").strip()
        image = attrs.get("image")
        if not content and not image:
            raise serializers.ValidationError(
                "A message must contain text, a photo, or both."
            )
        attrs["content"] = content
        return attrs

    def to_representation(self, instance):
        representation = super().to_representation(instance)
        if instance.image:
            representation["image"] = stored_media_url(
                instance.image.name,
                self.context.get("request"),
            )
        return representation


class UserReportSerializer(serializers.ModelSerializer):
    reported = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(),
    )
    conversation_id = serializers.PrimaryKeyRelatedField(
        source="conversation",
        queryset=Conversation.objects.all(),
        required=False,
        allow_null=True,
        write_only=True,
    )
    reporter = serializers.PrimaryKeyRelatedField(read_only=True)
    status = serializers.CharField(read_only=True)

    class Meta:
        model = UserReport
        fields = (
            "id",
            "reporter",
            "reported",
            "conversation_id",
            "reason",
            "status",
            "created_at",
        )
        read_only_fields = ("id", "reporter", "status", "created_at")

    def validate(self, attrs):
        reporter = self.context["request"].user
        reported = attrs["reported"]
        conversation = attrs.get("conversation")
        if reported == reporter:
            raise serializers.ValidationError({"reported": "You cannot report yourself."})
        if not conversation:
            raise serializers.ValidationError(
                {"conversation_id": "Select the conversation related to this report."}
            )
        if not conversation.participants.filter(pk=reporter.pk).exists():
            raise serializers.ValidationError(
                {"conversation_id": "You are not a participant in this conversation."}
            )
        if not conversation.participants.filter(pk=reported.pk).exists():
            raise serializers.ValidationError(
                {"reported": "The reported user is not in this conversation."}
            )
        return attrs

    def create(self, validated_data):
        return UserReport.objects.create(
            reporter=self.context["request"].user,
            **validated_data,
        )

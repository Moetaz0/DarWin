from rest_framework import serializers

from config.media import stored_media_url
from .models import (
    AssistantConversation,
    AssistantMessage,
    Building,
    BuildingPhoto,
)


class AssistantConversationCreateSerializer(serializers.Serializer):
    message = serializers.CharField(
        min_length=1,
        max_length=1000,
        trim_whitespace=True,
    )


class AssistantMessageReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = AssistantMessage
        fields = (
            "id",
            "role",
            "content",
            "status",
            "recommendations",
            "created_at",
        )
        read_only_fields = fields


class AssistantConversationSerializer(serializers.ModelSerializer):
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = AssistantConversation
        fields = ("id", "title", "created_at", "updated_at", "last_message")
        read_only_fields = fields

    def get_last_message(self, conversation):
        messages = getattr(conversation, "_ordered_messages", None)
        if messages is not None:
            message = messages[0] if messages else None
        else:
            message = conversation.messages.order_by("-pk").first()
        if message is None:
            return None
        return AssistantMessageReadSerializer(message).data


class AssistantHistoryMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("user", "assistant"))
    content = serializers.CharField(
        min_length=1,
        max_length=1000,
        trim_whitespace=True,
    )


class AssistantChatRequestSerializer(serializers.Serializer):
    message = serializers.CharField(
        min_length=1,
        max_length=1000,
        trim_whitespace=True,
    )
    history = AssistantHistoryMessageSerializer(
        many=True,
        required=False,
        max_length=8,
    )


class RoomDescriptionRequestSerializer(serializers.Serializer):
    language = serializers.ChoiceField(
        choices=("en", "fr", "ar"),
        required=False,
        default="en",
    )


class BuildingPhotoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = BuildingPhoto
        fields = (
            "id",
            "sha256",
            "original_name",
            "content_type",
            "url",
            "room_category",
            "room_confidence",
            "brightness",
            "quality_score",
            "quality_warnings",
            "created_at",
        )
        read_only_fields = fields

    def get_url(self, photo):
        request = self.context.get("request")
        return stored_media_url(photo.storage_key, request)


class BuildingSerializer(serializers.ModelSerializer):
    landlord = serializers.PrimaryKeyRelatedField(read_only=True)
    photos = BuildingPhotoSerializer(many=True, read_only=True)
    photo_groups = serializers.SerializerMethodField()
    cover_photo = serializers.SerializerMethodField()
    photo_coach = serializers.SerializerMethodField()

    REQUIRED_ROOMS = ("bathroom", "bedroom", "kitchen", "living_room")

    class Meta:
        model = Building
        fields = (
            "id",
            "landlord",
            "title",
            "description",
            "address",
            "latitude",
            "longitude",
            "photos",
            "photo_groups",
            "cover_photo",
            "photo_coach",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "landlord", "photos", "created_at", "updated_at")

    def _photo_data(self, building):
            if not hasattr(self, "_photo_data_cache"):
                self._photo_data_cache = {}
            if building.pk not in self._photo_data_cache:
                self._photo_data_cache[building.pk] = list(
                    BuildingPhotoSerializer(
                        building.photos.all(),
                        many=True,
                        context=self.context,
                    ).data
                )
            return self._photo_data_cache[building.pk]

    def get_photo_groups(self, building):
        groups = {}
        for photo in self._photo_data(building):
            category = photo["room_category"] or "unclassified"
            groups.setdefault(category, []).append(photo)
        return [
            {
                "room_category": category,
                "count": len(photos),
                "photos": photos,
            }
            for category, photos in sorted(groups.items())
        ]

    def get_cover_photo(self, building):
        photos = self._photo_data(building)
        if not photos:
            return None
        return max(
            photos,
            key=lambda photo: (
                photo["quality_score"] or 0,
                photo["room_confidence"] or 0,
            ),
        )

    def get_photo_coach(self, building):
        request = self.context.get("request")
        if (
            request is None
            or not request.user.is_authenticated
            or request.user.pk != building.landlord_id
        ):
            return None

        photos = self._photo_data(building)
        available_rooms = {photo["room_category"] for photo in photos}
        suggestions = [
            {"type": "missing_room", "room_category": room}
            for room in self.REQUIRED_ROOMS
            if room not in available_rooms
        ]
        suggestions.extend(
            {
                "type": "quality_issue",
                "photo_id": photo["id"],
                "issue": warning,
            }
            for photo in photos
            for warning in photo["quality_warnings"]
        )
        return {"suggestions": suggestions}

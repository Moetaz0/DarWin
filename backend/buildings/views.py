import logging

from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework.views import APIView

from .models import AssistantConversation, AssistantMessage, Building, BuildingPhoto
from .permissions import IsLandlordOrReadOnly
from .serializers import (
    AssistantConversationCreateSerializer,
    AssistantConversationSerializer,
    AssistantMessageReadSerializer,
    AssistantChatRequestSerializer,
    BuildingPhotoSerializer,
    BuildingSerializer,
    RoomDescriptionRequestSerializer,
)
from .services import (
    ALLOWED_IMAGE_TYPES,
    MAX_PHOTO_SIZE,
    add_photos,
    analyze_photo_with_ml,
    ask_local_assistant,
    describe_room_with_local_model,
    ensure_photo_embedding,
    find_similar_buildings,
    remove_photos,
)
from .tasks import generate_assistant_reply

logger = logging.getLogger(__name__)


def _create_assistant_turn(owner, message, conversation=None):
    with transaction.atomic():
        if conversation is None:
            conversation = AssistantConversation.objects.create(
                owner=owner,
                title=message[:150],
            )
        else:
            conversation = AssistantConversation.objects.select_for_update().get(
                pk=conversation.pk,
                owner=owner,
            )
            if conversation.messages.filter(
                role=AssistantMessage.Role.ASSISTANT,
                status=AssistantMessage.Status.PENDING,
            ).exists():
                raise ValidationError(
                    {
                        "message": (
                            "Wait for the assistant to finish before sending "
                            "another message."
                        )
                    }
                )

        user_message = AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.USER,
            content=message,
        )
        assistant_message = AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.ASSISTANT,
            content="",
            status=AssistantMessage.Status.PENDING,
        )
        conversation.save(update_fields=("updated_at",))

    try:
        generate_assistant_reply.delay(assistant_message.pk)
    except Exception:
        logger.exception(
            "Could not queue assistant message %s.",
            assistant_message.pk,
        )
        AssistantMessage.objects.filter(pk=assistant_message.pk).update(
            status=AssistantMessage.Status.FAILED,
        )
        assistant_message.status = AssistantMessage.Status.FAILED

    return conversation, user_message, assistant_message


def _similar_buildings_response(request, embedding, exclude_building_id=None):
    results = find_similar_buildings(
        embedding,
        exclude_building_id=exclude_building_id,
    )
    serialized_results = [
        {
            "similarity_score": result["similarity_score"],
            "matched_photo": BuildingPhotoSerializer(
                result["photo"],
                context={"request": request},
            ).data,
            "building": BuildingSerializer(
                result["building"],
                context={"request": request},
            ).data,
        }
        for result in results
    ]
    return Response({"results": serialized_results})


class AssistantChatView(APIView):
    permission_classes = (IsAuthenticated,)

    def post(self, request):
        serializer = AssistantChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = ask_local_assistant(
            serializer.validated_data["message"],
            serializer.validated_data.get("history", []),
        )
        return Response(result)


class AssistantConversationListCreateView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        conversations = (
            AssistantConversation.objects.filter(owner=request.user)
            .prefetch_related(
                Prefetch(
                    "messages",
                    queryset=AssistantMessage.objects.order_by("-pk")[:1],
                    to_attr="_ordered_messages",
                )
            )[:50]
        )
        return Response(AssistantConversationSerializer(conversations, many=True).data)

    def post(self, request):
        serializer = AssistantConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation, user_message, assistant_message = _create_assistant_turn(
            request.user,
            serializer.validated_data["message"],
        )
        return Response(
            {
                "conversation": AssistantConversationSerializer(conversation).data,
                "messages": AssistantMessageReadSerializer(
                    (user_message, assistant_message),
                    many=True,
                ).data,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class AssistantConversationMessagesView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get_conversation(self, request, conversation_id):
        return get_object_or_404(
            AssistantConversation,
            pk=conversation_id,
            owner=request.user,
        )

    def get(self, request, conversation_id):
        conversation = self.get_conversation(request, conversation_id)
        messages = conversation.messages.order_by("pk")
        return Response(AssistantMessageReadSerializer(messages, many=True).data)

    def post(self, request, conversation_id):
        serializer = AssistantConversationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation = self.get_conversation(request, conversation_id)
        _, user_message, assistant_message = _create_assistant_turn(
            request.user,
            serializer.validated_data["message"],
            conversation=conversation,
        )
        return Response(
            AssistantMessageReadSerializer(
                (user_message, assistant_message),
                many=True,
            ).data,
            status=status.HTTP_202_ACCEPTED,
        )


class AssistantConversationDetailView(APIView):
    authentication_classes = (JWTAuthentication,)
    permission_classes = (IsAuthenticated,)

    def delete(self, request, conversation_id):
        conversation = get_object_or_404(
            AssistantConversation,
            pk=conversation_id,
            owner=request.user,
        )
        conversation.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoomDescriptionView(APIView):
    permission_classes = (IsAuthenticated,)
    parser_classes = (FormParser, MultiPartParser)

    def post(self, request):
        uploaded_file = request.FILES.get("photo")
        if uploaded_file is None:
            raise ValidationError({"photo": "Upload a room photo to describe it."})
        if uploaded_file.content_type not in ALLOWED_IMAGE_TYPES:
            raise ValidationError({"photo": "Upload a supported image file."})
        if uploaded_file.size > MAX_PHOTO_SIZE:
            raise ValidationError({"photo": "The photo exceeds the 10 MB limit."})

        serializer = RoomDescriptionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = describe_room_with_local_model(
            uploaded_file.read(),
            uploaded_file.content_type,
            serializer.validated_data["language"],
        )
        return Response(result)


class SimilarHomesUploadView(APIView):
    permission_classes = (AllowAny,)
    parser_classes = (FormParser, MultiPartParser)

    def post(self, request):
        uploaded_file = request.FILES.get("photo")
        if uploaded_file is None:
            raise ValidationError({"photo": "Upload a photo to find similar homes."})
        if uploaded_file.content_type not in ALLOWED_IMAGE_TYPES:
            raise ValidationError({"photo": "Upload a supported image file."})
        if uploaded_file.size > MAX_PHOTO_SIZE:
            raise ValidationError({"photo": "The photo exceeds the 10 MB limit."})

        analysis = analyze_photo_with_ml(
            uploaded_file.read(),
            uploaded_file.content_type,
        )
        return _similar_buildings_response(request, analysis["image_embedding"])


class SimilarHomesForPhotoView(APIView):
    permission_classes = (AllowAny,)

    def get(self, request, photo_id):
        photo = get_object_or_404(
            BuildingPhoto.objects.select_related("building"),
            pk=photo_id,
        )
        embedding = ensure_photo_embedding(photo)
        return _similar_buildings_response(
            request,
            embedding,
            exclude_building_id=photo.building_id,
        )


class BuildingViewSet(viewsets.ModelViewSet):
    queryset = Building.objects.select_related("landlord").prefetch_related("photos")
    serializer_class = BuildingSerializer
    permission_classes = (IsLandlordOrReadOnly,)
    authentication_classes = (JWTAuthentication,)
    parser_classes = (JSONParser, MultiPartParser, FormParser)

    def perform_create(self, serializer):
        with transaction.atomic():
            building = serializer.save(landlord=self.request.user)
            add_photos(building, self.request.FILES.getlist("photos"))

    def perform_update(self, serializer):
        with transaction.atomic():
            building = serializer.save()
            add_photos(building, self.request.FILES.getlist("photos"))
            remove_photos(building, self._photo_ids_to_remove())

    def _photo_ids_to_remove(self):
        values = (
            self.request.data.getlist("remove_photo_ids")
            if hasattr(self.request.data, "getlist")
            else self.request.data.get("remove_photo_ids", [])
        )
        if not values:
            values = self.request.data.get("remove_photo_ids", [])
        if isinstance(values, str):
            values = [value.strip() for value in values.split(",") if value.strip()]
        try:
            return [int(value) for value in values]
        except (TypeError, ValueError) as error:
            from rest_framework.exceptions import ValidationError

            raise ValidationError(
                {"remove_photo_ids": "Photo IDs must be integers."}
            ) from error

    def destroy(self, request, *args, **kwargs):
        building = self.get_object()
        for photo in building.photos.all():
            from django.core.files.storage import default_storage

            default_storage.delete(photo.storage_key)
        return super().destroy(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return Response(response.data, status=status.HTTP_201_CREATED)

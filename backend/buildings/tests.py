import hashlib
import json
import tempfile
from io import BytesIO
from unittest.mock import MagicMock, call, mock_open, patch
from urllib.error import HTTPError, URLError

from channels.layers import get_channel_layer
from channels.testing import WebsocketCommunicator
from django.contrib import admin, messages
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import (
    RequestFactory,
    SimpleTestCase,
    TestCase,
    TransactionTestCase,
    override_settings,
)
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from config.asgi import application
from users.models import User

from .admin import BuildingAdmin
from .models import AssistantConversation, AssistantMessage, Building, BuildingPhoto
from .services import (
    PhotoAnalysisUnavailable,
    analyze_photo_with_ml,
    ask_local_assistant,
    compose_building_description,
    describe_room_with_local_model,
    get_ml_service_health,
    is_ml_service_healthy,
    ml_health_summary,
)
from .tasks import (
    analyze_building_photos,
    generate_assistant_reply,
    generate_building_description,
)

TEST_EMBEDDING = [1.0] + [0.0] * 575


class PhotoAnalysisServiceTests(SimpleTestCase):
    def test_ml_analysis_response_is_parsed(self):
        payload = {
            "room_category": "bathroom",
            "room_confidence": 0.94,
            "brightness": 0.48,
            "quality_score": 0.87,
            "quality_warnings": [],
            "image_embedding": TEST_EMBEDDING,
        }
        with patch(
            "buildings.services.urlopen",
            return_value=BytesIO(json.dumps(payload).encode("utf-8")),
        ):
            result = analyze_photo_with_ml(b"image", "image/png")

        self.assertEqual(result, payload)

    def test_unavailable_ml_service_is_reported_as_503(self):
        with patch("buildings.services.urlopen", side_effect=URLError("offline")):
            with self.assertRaises(PhotoAnalysisUnavailable) as error:
                analyze_photo_with_ml(b"image", "image/png")

        self.assertEqual(error.exception.status_code, 503)


@override_settings(
    DARWIN_ML_SERVICE_URL="http://ml.test",
    DARWIN_ML_HEALTH_CACHE_SECONDS=0,
)
class MlHealthServiceTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_healthy_payload_is_normalized(self):
        payload = {
            "status": "healthy",
            "service": "darwin-ai",
            "redis": "connected",
            "celery_worker": "available",
        }
        with patch(
            "buildings.services.urlopen",
            return_value=BytesIO(json.dumps(payload).encode("utf-8")),
        ) as open_url:
            status = get_ml_service_health(use_cache=False)

        self.assertTrue(is_ml_service_healthy(status))
        self.assertEqual(status["redis"], "connected")
        self.assertEqual(status["celery_worker"], "available")
        self.assertTrue(open_url.call_args.args[0].full_url.endswith("/health"))

    def test_degraded_503_keeps_worker_diagnostic(self):
        payload = {
            "status": "degraded",
            "service": "darwin-ai",
            "redis": "connected",
            "celery_worker": "unavailable",
        }
        error = HTTPError(
            "http://ml.test/health",
            503,
            "Service Unavailable",
            {},
            BytesIO(json.dumps(payload).encode("utf-8")),
        )
        with patch("buildings.services.urlopen", side_effect=error):
            status = get_ml_service_health(use_cache=False)

        self.assertFalse(is_ml_service_healthy(status))
        self.assertEqual(status["celery_worker"], "unavailable")
        self.assertEqual(
            ml_health_summary(status),
            "worker ML indisponible",
        )

    def test_unreachable_service_is_reported_not_raised(self):
        with patch("buildings.services.urlopen", side_effect=URLError("offline")):
            status = get_ml_service_health(use_cache=False)

        self.assertEqual(status["status"], "unavailable")
        self.assertIn("offline", ml_health_summary(status))

    @override_settings(DARWIN_ML_HEALTH_CACHE_SECONDS=30)
    def test_display_probe_is_cached(self):
        payload = {"status": "healthy"}
        with patch(
            "buildings.services.urlopen",
            return_value=BytesIO(json.dumps(payload).encode("utf-8")),
        ) as open_url:
            get_ml_service_health()
            get_ml_service_health()

        self.assertEqual(open_url.call_count, 1)


class AssistantServiceTests(SimpleTestCase):
    def test_chat_sends_history_and_listing_context_to_local_service(self):
        response_body = BytesIO(b'{"reply": "Hello"}')
        with patch(
            "buildings.services.urlopen",
            return_value=response_body,
        ) as open_url:
            result = ask_local_assistant(
                "Hi",
                [{"role": "user", "content": "Hello"}],
            )

        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(result, {"reply": "Hello"})
        self.assertTrue(request.full_url.endswith("/assistant/chat"))
        self.assertEqual(payload["history"], [{"role": "user", "content": "Hello"}])
        self.assertEqual(payload["listings"], [])

    def test_room_description_forwards_photo_and_language(self):
        response_body = BytesIO(
            b'{"room_category":"bedroom","description":"Draft"}'
        )
        with patch(
            "buildings.services.urlopen",
            return_value=response_body,
        ) as open_url:
            result = describe_room_with_local_model(
                b"room image",
                "image/png",
                "fr",
            )

        request = open_url.call_args.args[0]
        self.assertEqual(
            result,
            {"room_category": "bedroom", "description": "Draft"},
        )
        self.assertTrue(request.full_url.endswith("/assistant/describe-room?language=fr"))
        self.assertEqual(request.data, b"room image")
        self.assertEqual(request.get_header("Content-type"), "image/png")


class BuildingApiTests(APITestCase):
    def setUp(self):
        self.media_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.media_dir.cleanup)
        storage_settings = override_settings(
            DARWIN_USE_MINIO=False,
            MEDIA_ROOT=self.media_dir.name,
            STORAGES={
                "default": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage",
                    "OPTIONS": {"allow_overwrite": True},
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            },
        )
        storage_settings.enable()
        self.addCleanup(storage_settings.disable)

        self.landlord = User.objects.create_user(
            username="landlord",
            email="landlord@example.com",
            password="secure-pass-123",
            role=User.Role.LANDLORD,
        )
        self.authenticate_as(self.landlord)

    def authenticate_as(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def create_building_with_photo(self, title, photo_name, photo_bytes, embedding):
        analysis = {
            "room_category": "living_room",
            "room_confidence": 0.9,
            "brightness": 0.5,
            "quality_score": 0.8,
            "quality_warnings": [],
            "image_embedding": embedding,
        }
        with patch("buildings.services.analyze_photo_with_ml", return_value=analysis):
            response = self.client.post(
                "/api/buildings/",
                {
                    "title": title,
                    "description": "",
                    "address": "4 Main Street",
                    "latitude": "36.806500",
                    "longitude": "10.181500",
                    "photos": SimpleUploadedFile(
                        photo_name,
                        photo_bytes,
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )
        self.assertEqual(response.status_code, 201)
        return response.data["id"], response.data["photos"][0]["id"]

    def test_landlord_can_create_building_with_hashed_photos(self):
        photo_content = b"fake-png-content"
        analysis = {
            "room_category": "bedroom",
            "room_confidence": 0.91,
            "brightness": 0.54,
            "quality_score": 0.82,
            "quality_warnings": [],
            "image_embedding": TEST_EMBEDDING,
        }
        with patch("buildings.services.analyze_photo_with_ml", return_value=analysis):
            response = self.client.post(
                "/api/buildings/",
                {
                    "title": "Sunny apartment",
                    "description": "A central apartment.",
                    "address": "1 Main Street",
                    "latitude": "36.806500",
                    "longitude": "10.181500",
                    "photos": SimpleUploadedFile(
                        "front.png", photo_content, content_type="image/png"
                    ),
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        building = Building.objects.get()
        self.assertEqual(building.landlord, self.landlord)
        self.assertEqual(
            building.photos.get().sha256,
            hashlib.sha256(photo_content).hexdigest(),
        )
        self.assertEqual(len(response.data["photos"]), 1)
        self.assertEqual(response.data["photo_groups"][0]["room_category"], "bedroom")
        self.assertEqual(response.data["cover_photo"]["quality_score"], 0.82)
        self.assertIn(
            {"type": "missing_room", "room_category": "bathroom"},
            response.data["photo_coach"]["suggestions"],
        )

    def test_building_photo_coach_reports_quality_warnings(self):
        image_analyses = [
            {
                "room_category": "bathroom",
                "room_confidence": 0.92,
                "brightness": 0.18,
                "quality_score": 0.4,
                "quality_warnings": ["too_dark"],
                "image_embedding": TEST_EMBEDDING,
            },
            {
                "room_category": "kitchen",
                "room_confidence": 0.88,
                "brightness": 0.56,
                "quality_score": 0.93,
                "quality_warnings": [],
                "image_embedding": [0.0, 1.0] + [0.0] * 574,
            },
        ]
        with patch(
            "buildings.services.analyze_photo_with_ml",
            side_effect=image_analyses,
        ):
            response = self.client.post(
                "/api/buildings/",
                {
                    "title": "Bright apartment",
                    "description": "Two analyzed photos.",
                    "address": "2 Main Street",
                    "latitude": "36.806500",
                    "longitude": "10.181500",
                    "photos": [
                        SimpleUploadedFile(
                            "bathroom.png",
                            b"bathroom image",
                            content_type="image/png",
                        ),
                        SimpleUploadedFile(
                            "kitchen.png",
                            b"kitchen image",
                            content_type="image/png",
                        ),
                    ],
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            {
                group["room_category"]: group["count"]
                for group in response.data["photo_groups"]
            },
            {"bathroom": 1, "kitchen": 1},
        )
        self.assertEqual(response.data["cover_photo"]["room_category"], "kitchen")
        quality_issue = {
            "type": "quality_issue",
            "photo_id": response.data["photos"][0]["id"],
            "issue": "too_dark",
        }
        self.assertIn(
            quality_issue,
            response.data["photo_coach"]["suggestions"],
        )

    def test_photo_coach_is_only_visible_to_the_building_owner(self):
        with patch(
            "buildings.services.analyze_photo_with_ml",
            return_value={
                "room_category": "bedroom",
                "room_confidence": 0.9,
                "brightness": 0.5,
                "quality_score": 0.8,
                "quality_warnings": [],
                "image_embedding": TEST_EMBEDDING,
            },
        ):
            create_response = self.client.post(
                "/api/buildings/",
                {
                    "title": "Owner-only advice",
                    "description": "",
                    "address": "3 Main Street",
                    "latitude": "36.806500",
                    "longitude": "10.181500",
                    "photos": SimpleUploadedFile(
                        "bedroom.png", b"bedroom image", content_type="image/png"
                    ),
                },
                format="multipart",
            )
        self.assertEqual(create_response.status_code, 201)
        client_user = User.objects.create_user(
            username="viewer",
            email="viewer@example.com",
            password="secure-pass-123",
            role=User.Role.CLIENT,
        )
        self.authenticate_as(client_user)

        response = self.client.get(f"/api/buildings/{create_response.data['id']}/")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["photo_coach"])

    def test_uploaded_photo_search_returns_similar_buildings(self):
        matching_embedding = [1.0] + [0.0] * 575
        unrelated_embedding = [0.0, 1.0] + [0.0] * 574
        matching_id, matching_photo_id = self.create_building_with_photo(
            "Matching home",
            "matching.png",
            b"matching image",
            matching_embedding,
        )
        unrelated_id, _ = self.create_building_with_photo(
            "Unrelated home",
            "unrelated.png",
            b"unrelated image",
            unrelated_embedding,
        )

        with patch(
            "buildings.views.analyze_photo_with_ml",
            return_value={
                "room_category": "living_room",
                "room_confidence": 0.9,
                "brightness": 0.5,
                "quality_score": 0.8,
                "quality_warnings": [],
                "image_embedding": matching_embedding,
            },
        ):
            response = self.client.post(
                "/api/buildings/similar/",
                {
                    "photo": SimpleUploadedFile(
                        "query.png",
                        b"query image",
                        content_type="image/png",
                    ),
                },
                format="multipart",
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [result["building"]["id"] for result in response.data["results"]],
            [matching_id, unrelated_id],
        )
        self.assertEqual(response.data["results"][0]["similarity_score"], 1.0)
        self.assertEqual(
            response.data["results"][0]["matched_photo"]["id"],
            matching_photo_id,
        )

    def test_existing_photo_search_excludes_its_own_building(self):
        source_id, source_photo_id = self.create_building_with_photo(
            "Source home",
            "source.png",
            b"source image",
            [1.0] + [0.0] * 575,
        )
        similar_id, similar_photo_id = self.create_building_with_photo(
            "Similar home",
            "similar.png",
            b"similar image",
            [0.8, 0.6] + [0.0] * 574,
        )

        response = self.client.get(
            f"/api/building-photos/{source_photo_id}/similar/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn(
            source_id,
            [result["building"]["id"] for result in response.data["results"]],
        )
        self.assertEqual(response.data["results"][0]["building"]["id"], similar_id)
        self.assertEqual(response.data["results"][0]["similarity_score"], 0.8)
        self.assertEqual(
            response.data["results"][0]["matched_photo"]["id"],
            similar_photo_id,
        )

    def test_client_cannot_create_building(self):
        client_user = User.objects.create_user(
            username="client",
            email="client@example.com",
            password="secure-pass-123",
            role=User.Role.CLIENT,
        )
        self.authenticate_as(client_user)

        response = self.client.post(
            "/api/buildings/",
            {
                "title": "Not allowed",
                "address": "1 Main Street",
                "latitude": "36.806500",
                "longitude": "10.181500",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_missing_jwt_cannot_create_building(self):
        self.client.credentials()

        response = self.client.post(
            "/api/buildings/",
            {
                "title": "No token",
                "address": "1 Main Street",
                "latitude": "36.806500",
                "longitude": "10.181500",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    def test_invalid_jwt_cannot_create_building(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer invalid-token")

        response = self.client.post(
            "/api/buildings/",
            {
                "title": "Invalid token",
                "address": "1 Main Street",
                "latitude": "36.806500",
                "longitude": "10.181500",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 401)

    @patch("buildings.services._request_assistant_service")
    def test_assistant_listing_context_includes_recommendation_facts(
        self,
        request_assistant,
    ):
        building = Building.objects.create(
            landlord=self.landlord,
            title="Tunis bright apartment",
            description="A bright apartment near the center.",
            address="Tunis",
            latitude="36.806500",
            longitude="10.181500",
        )
        BuildingPhoto.objects.create(
            building=building,
            sha256="a" * 64,
            storage_key="buildings/test-bedroom.png",
            original_name="bedroom.png",
            content_type="image/png",
            room_category="bedroom",
        )
        BuildingPhoto.objects.create(
            building=building,
            sha256="b" * 64,
            storage_key="buildings/test-living-room.png",
            original_name="living-room.png",
            content_type="image/png",
            room_category="living_room",
        )
        request_assistant.return_value = {"reply": "Recommendation"}

        ask_local_assistant("Recommend a bright home in Tunis", [])

        payload = json.loads(request_assistant.call_args.args[1])
        listing = payload["listings"][0]
        self.assertEqual(listing["title"], "Tunis bright apartment")
        self.assertEqual(listing["address"], "Tunis")
        self.assertEqual(
            listing["room_counts"],
            {"bedroom": 1, "living_room": 1},
        )
        self.assertEqual(listing["latitude"], "36.806500")
        self.assertEqual(listing["longitude"], "10.181500")


class AssistantConversationApiTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="assistant_owner",
            email="assistant_owner@example.com",
            password="secure-pass-123",
        )
        self.authenticate_as(self.owner)

    def authenticate_as(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    @patch("buildings.views.generate_assistant_reply.delay")
    def test_create_and_load_persisted_assistant_conversation(self, queue_reply):
        response = self.client.post(
            "/api/assistant/conversations/",
            {"message": "Find homes in Tunis"},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        conversation = AssistantConversation.objects.get(owner=self.owner)
        self.assertEqual(conversation.title, "Find homes in Tunis")
        self.assertEqual(
            [message["role"] for message in response.data["messages"]],
            ["user", "assistant"],
        )
        self.assertEqual(response.data["messages"][1]["status"], "pending")
        queue_reply.assert_called_once_with(response.data["messages"][1]["id"])

        listing = self.client.get("/api/assistant/conversations/")
        self.assertEqual(len(listing.data), 1)
        self.assertEqual(listing.data[0]["id"], conversation.pk)

        messages = self.client.get(
            f"/api/assistant/conversations/{conversation.pk}/messages/"
        )
        self.assertEqual(len(messages.data), 2)

    @patch("buildings.views.generate_assistant_reply.delay")
    def test_pending_reply_prevents_overlapping_user_turns(self, queue_reply):
        create = self.client.post(
            "/api/assistant/conversations/",
            {"message": "First question"},
            format="json",
        )
        conversation_id = create.data["conversation"]["id"]

        response = self.client.post(
            f"/api/assistant/conversations/{conversation_id}/messages/",
            {"message": "Second question"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            AssistantMessage.objects.filter(
                conversation_id=conversation_id,
                role=AssistantMessage.Role.USER,
            ).count(),
            1,
        )
        queue_reply.assert_called_once()

    @patch("buildings.views.generate_assistant_reply.delay")
    def test_conversations_are_private_to_their_owner(self, queue_reply):
        create = self.client.post(
            "/api/assistant/conversations/",
            {"message": "Private question"},
            format="json",
        )
        conversation_id = create.data["conversation"]["id"]
        outsider = User.objects.create_user(
            username="assistant_outsider",
            email="assistant_outsider@example.com",
            password="secure-pass-123",
        )
        self.authenticate_as(outsider)

        self.assertEqual(self.client.get("/api/assistant/conversations/").data, [])
        self.assertEqual(
            self.client.get(
                f"/api/assistant/conversations/{conversation_id}/messages/"
            ).status_code,
            404,
        )

    @patch("buildings.views.generate_assistant_reply.delay")
    def test_owner_can_delete_conversation_and_messages(self, queue_reply):
        create = self.client.post(
            "/api/assistant/conversations/",
            {"message": "Delete this chat"},
            format="json",
        )
        conversation_id = create.data["conversation"]["id"]

        response = self.client.delete(
            f"/api/assistant/conversations/{conversation_id}/"
        )

        self.assertEqual(response.status_code, 204)
        self.assertFalse(
            AssistantConversation.objects.filter(pk=conversation_id).exists()
        )
        self.assertFalse(
            AssistantMessage.objects.filter(
                conversation_id=conversation_id
            ).exists()
        )

    @patch("buildings.views.generate_assistant_reply.delay")
    def test_non_owner_cannot_delete_conversation(self, queue_reply):
        create = self.client.post(
            "/api/assistant/conversations/",
            {"message": "Private chat"},
            format="json",
        )
        conversation_id = create.data["conversation"]["id"]
        outsider = User.objects.create_user(
            username="assistant_delete_outsider",
            email="assistant_delete_outsider@example.com",
            password="secure-pass-123",
        )
        token = str(RefreshToken.for_user(outsider).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

        response = self.client.delete(
            f"/api/assistant/conversations/{conversation_id}/"
        )

        self.assertEqual(response.status_code, 404)
        self.assertTrue(
            AssistantConversation.objects.filter(pk=conversation_id).exists()
        )


class AssistantReplyTaskTests(TestCase):
    def test_task_saves_reply_and_passes_previous_turns_as_history(self):
        owner = User.objects.create_user(
            username="assistant_task_owner",
            email="assistant_task_owner@example.com",
            password="secure-pass-123",
        )
        conversation = AssistantConversation.objects.create(
            owner=owner,
            title="Assistant history",
        )
        AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.USER,
            content="Earlier question",
        )
        AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.ASSISTANT,
            content="Earlier answer",
        )
        current_user_message = AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.USER,
            content="Current question",
        )
        assistant_message = AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.ASSISTANT,
            content="",
            status=AssistantMessage.Status.PENDING,
        )

        with (
            patch(
                "buildings.tasks.ask_local_assistant",
                return_value={
                    "reply": "A saved reply",
                    "recommendations": [
                        {"id": 7, "title": "Tunis apartment", "address": "Tunis"}
                    ],
                },
            ) as ask_assistant,
            patch("buildings.tasks._broadcast_assistant_message") as broadcast,
        ):
            result = generate_assistant_reply.run(assistant_message.pk)

        assistant_message.refresh_from_db()
        self.assertEqual(result, AssistantMessage.Status.COMPLETE)
        self.assertEqual(assistant_message.content, "A saved reply")
        self.assertEqual(assistant_message.status, AssistantMessage.Status.COMPLETE)
        self.assertEqual(
            assistant_message.recommendations,
            [{"id": 7, "title": "Tunis apartment", "address": "Tunis"}],
        )
        ask_assistant.assert_called_once_with(
            current_user_message.content,
            [
                {"role": "user", "content": "Earlier question"},
                {"role": "assistant", "content": "Earlier answer"},
            ],
        )
        broadcast.assert_called_once()

    def test_task_marks_failed_reply_and_reraises_generation_error(self):
        owner = User.objects.create_user(
            username="assistant_failure_owner",
            email="assistant_failure_owner@example.com",
            password="secure-pass-123",
        )
        conversation = AssistantConversation.objects.create(
            owner=owner,
            title="Assistant failure",
        )
        AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.USER,
            content="Question",
        )
        assistant_message = AssistantMessage.objects.create(
            conversation=conversation,
            role=AssistantMessage.Role.ASSISTANT,
            content="",
            status=AssistantMessage.Status.PENDING,
        )

        with (
            patch(
                "buildings.tasks.ask_local_assistant",
                side_effect=RuntimeError("model unavailable"),
            ),
            patch("buildings.tasks._broadcast_assistant_message") as broadcast,
            self.assertRaisesRegex(RuntimeError, "model unavailable"),
        ):
            generate_assistant_reply.run(assistant_message.pk)

        assistant_message.refresh_from_db()
        self.assertEqual(assistant_message.status, AssistantMessage.Status.FAILED)
        broadcast.assert_called_once()


class BuildingMlTaskTests(TestCase):
    def setUp(self):
        health_patcher = patch(
            "buildings.tasks.get_ml_service_health",
            return_value={"status": "healthy"},
        )
        health_patcher.start()
        self.addCleanup(health_patcher.stop)

        self.landlord = User.objects.create_user(
            username="ml_task_landlord",
            email="ml_task_landlord@example.com",
            password="secure-pass-123",
        )
        self.building = Building.objects.create(
            landlord=self.landlord,
            title="Building awaiting ML",
            address="1 ML Street",
            latitude="36.806500",
            longitude="10.181500",
        )

    def test_task_analyzes_only_photos_without_embedding(self):
        pending = BuildingPhoto.objects.create(
            building=self.building,
            sha256="c" * 64,
            storage_key="buildings/pending.png",
            original_name="pending.png",
            content_type="image/png",
        )
        BuildingPhoto.objects.create(
            building=self.building,
            sha256="d" * 64,
            storage_key="buildings/done.png",
            original_name="done.png",
            content_type="image/png",
            embedding=TEST_EMBEDDING,
        )

        with (
            patch("buildings.tasks.ensure_photo_embedding") as ensure,
            patch(
                "buildings.tasks.compose_building_description",
                return_value="Bright apartment with a kitchen and a bedroom.",
            ) as compose,
        ):
            result = analyze_building_photos.run(self.building.pk)

        ensure.assert_called_once()
        self.assertEqual(ensure.call_args.args[0].pk, pending.pk)
        compose.assert_called_once_with(self.building, None)
        self.assertEqual(
            result,
            {
                "building_id": self.building.pk,
                "status": "completed",
                "analyzed": 1,
                "failed": 0,
                "description_generated": True,
            },
        )
        self.building.refresh_from_db()
        self.assertEqual(
            self.building.description,
            "Bright apartment with a kitchen and a bedroom.",
        )

    def test_task_reports_failed_photo_without_breaking_the_batch(self):
        BuildingPhoto.objects.create(
            building=self.building,
            sha256="e" * 64,
            storage_key="buildings/broken.png",
            original_name="broken.png",
            content_type="image/png",
        )

        with (
            patch(
                "buildings.tasks.ensure_photo_embedding",
                side_effect=RuntimeError("ml offline"),
            ),
            patch(
                "buildings.tasks.compose_building_description",
                return_value="Description from verified facts.",
            ),
        ):
            result = analyze_building_photos.run(self.building.pk)

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["analyzed"], 0)
        self.assertEqual(result["failed"], 1)
        self.assertTrue(result["description_generated"])

    def test_generate_description_task_overwrites_when_forced(self):
        self.building.description = "Old description"
        self.building.save()

        with patch(
            "buildings.tasks.compose_building_description",
            return_value="Nouvelle description.",
        ) as compose:
            result = generate_building_description.run(
                self.building.pk,
                force=True,
                language="fr",
            )

        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["description_generated"])
        compose.assert_called_once_with(self.building, "fr")
        self.building.refresh_from_db()
        self.assertEqual(self.building.description, "Nouvelle description.")

    def test_generate_description_task_keeps_manual_description_without_force(self):
        self.building.description = "Description rédigée à la main"
        self.building.save()

        with patch("buildings.tasks.compose_building_description") as compose:
            result = generate_building_description.run(self.building.pk)

        self.assertFalse(result["description_generated"])
        compose.assert_not_called()
        self.building.refresh_from_db()
        self.assertEqual(self.building.description, "Description rédigée à la main")

    def test_task_handles_deleted_building(self):
        result = analyze_building_photos.run(999_999)

        self.assertEqual(result["status"], "missing")
        self.assertEqual(result["analyzed"], 0)

    def test_analysis_task_retries_when_ml_service_is_degraded(self):
        degraded = {
            "status": "degraded",
            "redis": "connected",
            "celery_worker": "unavailable",
        }
        with (
            patch(
                "buildings.tasks.get_ml_service_health",
                return_value=degraded,
            ),
            patch.object(analyze_building_photos, "retry") as retry,
            patch("buildings.tasks.ensure_photo_embedding") as ensure,
            patch("buildings.tasks.compose_building_description") as compose,
        ):
            analyze_building_photos.run(self.building.pk)

        retry.assert_called_once()
        self.assertEqual(retry.call_args.kwargs["countdown"], 60)
        ensure.assert_not_called()
        compose.assert_not_called()

    def test_description_task_retries_when_ml_service_is_degraded(self):
        degraded = {"status": "unavailable", "detail": "offline"}
        with (
            patch(
                "buildings.tasks.get_ml_service_health",
                return_value=degraded,
            ),
            patch.object(generate_building_description, "retry") as retry,
            patch("buildings.tasks.compose_building_description") as compose,
        ):
            generate_building_description.run(self.building.pk, force=True)

        retry.assert_called_once()
        compose.assert_not_called()


class BuildingDescriptionServiceTests(TestCase):
    def setUp(self):
        self.landlord = User.objects.create_user(
            username="description_landlord",
            email="description_landlord@example.com",
            password="secure-pass-123",
            language="fr",
        )
        self.building = Building.objects.create(
            landlord=self.landlord,
            title="Appartement lumineux",
            address="Tunis",
            latitude="36.806500",
            longitude="10.181500",
        )

    def test_description_uses_room_descriptions_and_landlord_language(self):
        BuildingPhoto.objects.create(
            building=self.building,
            sha256="f" * 64,
            storage_key="buildings/kitchen.png",
            original_name="kitchen.png",
            content_type="image/png",
            room_category="kitchen",
            room_confidence=0.9,
            quality_score=0.8,
        )

        with (
            patch(
                "buildings.services.default_storage.open",
                mock_open(read_data=b"kitchen image"),
            ),
            patch(
                "buildings.services.describe_room_with_local_model",
                return_value={
                    "room_category": "kitchen",
                    "description": "Une cuisine lumineuse.",
                },
            ) as describe_room,
            patch(
                "buildings.services._request_assistant_service",
                return_value={"reply": "Appartement clair avec une cuisine."},
            ) as request_assistant,
        ):
            description = compose_building_description(self.building)

        self.assertEqual(description, "Appartement clair avec une cuisine.")
        describe_room.assert_called_once_with(b"kitchen image", "image/png", "fr")
        request_assistant.assert_called_once()
        args = request_assistant.call_args.args
        self.assertEqual(args[0], "/assistant/chat")
        payload = json.loads(args[1].decode("utf-8"))
        self.assertIn("Une cuisine lumineuse.", payload["message"])
        self.assertIn("français", payload["message"])
        self.assertEqual(payload["listings"][0]["title"], "Appartement lumineux")

    def test_description_falls_back_to_room_counts_without_photos(self):
        with patch(
            "buildings.services._request_assistant_service",
            return_value={"reply": "Appartement à Tunis."},
        ) as request_assistant:
            description = compose_building_description(self.building)

        self.assertEqual(description, "Appartement à Tunis.")
        payload = json.loads(request_assistant.call_args.args[1].decode("utf-8"))
        self.assertIn("only verified facts", payload["message"])


class BuildingAdminMlTests(TestCase):
    def setUp(self):
        health_patcher = patch(
            "buildings.admin.get_ml_service_health",
            return_value={"status": "healthy"},
        )
        health_patcher.start()
        self.addCleanup(health_patcher.stop)

        self.building_admin = BuildingAdmin(Building, admin.site)
        self.request = RequestFactory().post("/admin/buildings/building/add/")
        self.request.user = User.objects.create_superuser(
            username="ml_admin",
            email="ml_admin@example.com",
            password="secure-pass-123",
        )
        self.landlord = User.objects.create_user(
            username="ml_admin_landlord",
            email="ml_admin_landlord@example.com",
            password="secure-pass-123",
        )

    def _new_building(self, title="Admin building"):
        return Building(
            landlord=self.landlord,
            title=title,
            address="2 ML Street",
            latitude="36.806500",
            longitude="10.181500",
        )

    def test_creating_a_building_queues_ml_analysis(self):
        building = self._new_building()

        with (
            patch.object(self.building_admin, "message_user") as message_user,
            patch("buildings.admin.analyze_building_photos.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.save_model(self.request, building, None, False)

        delay.assert_called_once_with(building.pk)
        message_user.assert_called_once()

    def test_updating_a_building_does_not_queue_again(self):
        building = self._new_building()
        building.save()

        with (
            patch.object(self.building_admin, "message_user") as message_user,
            patch("buildings.admin.analyze_building_photos.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            building.title = "Updated by admin"
            self.building_admin.save_model(self.request, building, None, True)

        delay.assert_not_called()
        message_user.assert_not_called()

    def test_admin_action_queues_each_selected_building(self):
        first = self._new_building("First")
        first.save()
        second = self._new_building("Second")
        second.save()

        with (
            patch.object(self.building_admin, "message_user") as message_user,
            patch("buildings.admin.analyze_building_photos.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.queue_ml_analysis(
                self.request,
                Building.objects.filter(pk__in=[first.pk, second.pk]),
            )

        delay.assert_has_calls([call(first.pk), call(second.pk)], any_order=True)
        message_user.assert_called_once()
        self.assertEqual(message_user.call_args.args[2], messages.SUCCESS)

    def test_admin_action_warns_when_redis_is_unavailable(self):
        building = self._new_building()
        building.save()

        with (
            patch.object(self.building_admin, "message_user") as message_user,
            patch(
                "buildings.admin.analyze_building_photos.delay",
                side_effect=RuntimeError("redis unavailable"),
            ),
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.queue_ml_analysis(
                self.request,
                Building.objects.filter(pk=building.pk),
            )

        message_user.assert_called_once()
        self.assertEqual(message_user.call_args.args[2], messages.WARNING)

    def test_admin_action_does_not_queue_when_ml_service_is_degraded(self):
        building = self._new_building()
        building.save()
        degraded = {
            "status": "degraded",
            "redis": "connected",
            "celery_worker": "unavailable",
        }

        with (
            patch(
                "buildings.admin.get_ml_service_health",
                return_value=degraded,
            ),
            patch.object(self.building_admin, "message_user") as message_user,
            patch("buildings.admin.analyze_building_photos.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.queue_ml_analysis(
                self.request,
                Building.objects.filter(pk=building.pk),
            )

        delay.assert_not_called()
        message_user.assert_called_once()
        self.assertEqual(message_user.call_args.args[2], messages.WARNING)
        self.assertIn("worker ML indisponible", message_user.call_args.args[1])

    def test_creating_a_building_does_not_queue_when_ml_service_is_unavailable(self):
        building = self._new_building()

        with (
            patch(
                "buildings.admin.get_ml_service_health",
                return_value={"status": "unavailable", "detail": "offline"},
            ),
            patch.object(self.building_admin, "message_user") as message_user,
            patch("buildings.admin.analyze_building_photos.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.save_model(self.request, building, None, False)

        delay.assert_not_called()
        message_user.assert_called_once()
        self.assertEqual(message_user.call_args.args[2], messages.WARNING)
        self.assertIn("service ML injoignable", message_user.call_args.args[1])

    def test_admin_action_queues_description_regeneration(self):
        building = self._new_building()
        building.description = "Ancienne description"
        building.save()

        with (
            patch.object(self.building_admin, "message_user") as message_user,
            patch(
                "buildings.admin.generate_description_task.delay"
            ) as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            self.building_admin.regenerate_description(
                self.request,
                Building.objects.filter(pk=building.pk),
            )

        delay.assert_called_once_with(building.pk, force=True)
        message_user.assert_called_once()
        self.assertEqual(message_user.call_args.args[2], messages.SUCCESS)


IN_MEMORY_CHANNEL_LAYERS = {
    "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class AssistantConversationWebSocketTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="assistant_socket_owner",
            email="assistant_socket_owner@example.com",
            password="secure-pass-123",
        )
        self.outsider = User.objects.create_user(
            username="assistant_socket_outsider",
            email="assistant_socket_outsider@example.com",
            password="secure-pass-123",
        )
        self.conversation = AssistantConversation.objects.create(
            owner=self.owner,
            title="Live assistant",
        )
        self.owner_token = str(RefreshToken.for_user(self.owner).access_token)
        self.outsider_token = str(RefreshToken.for_user(self.outsider).access_token)

    async def test_owner_receives_assistant_updates_and_non_owner_is_rejected(self):
        communicator = WebsocketCommunicator(
            application,
            f"/ws/assistant/{self.conversation.pk}/?token={self.owner_token}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        channel_layer = get_channel_layer()
        await channel_layer.group_send(
            f"assistant_conversation_{self.conversation.pk}",
            {
                "type": "assistant.message",
                "message": {
                    "id": 9,
                    "role": "assistant",
                    "content": "Live reply",
                    "status": "complete",
                    "created_at": "2026-11-22T10:00:00+00:00",
                },
            },
        )
        event = await communicator.receive_json_from()
        self.assertEqual(event["type"], "message")
        self.assertEqual(event["content"], "Live reply")
        await communicator.disconnect()

        outsider = WebsocketCommunicator(
            application,
            f"/ws/assistant/{self.conversation.pk}/?token={self.outsider_token}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, close_code = await outsider.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

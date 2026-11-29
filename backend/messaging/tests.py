from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from io import BytesIO
from tempfile import TemporaryDirectory

from PIL import Image

from config.asgi import application
from users.models import User

from .models import Conversation, ConversationReadState, Message, UserBlock, UserReport

IN_MEMORY_CHANNEL_LAYERS = {
    "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
}


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class MessagingApiTests(APITestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username="sender",
            email="sender@example.com",
            password="secure-pass-123",
        )
        self.recipient = User.objects.create_user(
            username="recipient",
            email="recipient@example.com",
            password="secure-pass-123",
        )
        self.outsider = User.objects.create_user(
            username="outsider",
            email="outsider@example.com",
            password="secure-pass-123",
        )
        self.conversation = Conversation.objects.create(created_by=self.sender)
        self.conversation.participants.add(self.sender, self.recipient)

    def authenticate_as(self, user):
        token = str(RefreshToken.for_user(user).access_token)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_create_and_list_conversation(self):
        self.authenticate_as(self.sender)
        response = self.client.post(
            "/api/messages/conversations/",
            {
                "title": "Booking discussion",
                "participant_ids": [self.outsider.pk],
                "initial_message": "Can we discuss the apartment?",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.data["participants"],
            [self.sender.pk, self.outsider.pk],
        )
        self.assertEqual(response.data["status"], Conversation.Status.PENDING)
        self.assertEqual(
            {profile["id"] for profile in response.data["participant_profiles"]},
            {self.sender.pk, self.outsider.pk},
        )
        self.assertEqual(
            response.data["request_message"],
            "Can we discuss the apartment?",
        )
        request_message = Message.objects.get(conversation_id=response.data["id"])
        self.assertEqual(request_message.sender, self.sender)
        self.assertEqual(request_message.content, "Can we discuss the apartment?")

        listed = self.client.get("/api/messages/conversations/")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 2)

    def test_conversation_list_includes_latest_message(self):
        Message.objects.create(
            conversation=self.conversation,
            sender=self.sender,
            content="First message",
        )
        latest_message = Message.objects.create(
            conversation=self.conversation,
            sender=self.recipient,
            content="Latest message",
        )
        self.authenticate_as(self.sender)

        response = self.client.get("/api/messages/conversations/")

        self.assertEqual(response.status_code, 200)
        conversation = next(
            item for item in response.data if item["id"] == self.conversation.pk
        )
        self.assertEqual(conversation["last_message"]["id"], latest_message.pk)
        self.assertEqual(conversation["last_message"]["sender"], self.recipient.pk)
        self.assertEqual(
            conversation["last_message"]["content"], "Latest message"
        )
        self.assertIsNone(conversation["last_message"]["image"])
        self.assertTrue(conversation["last_message"]["created_at"])

    def test_request_requires_acceptance_before_messaging(self):
        self.authenticate_as(self.sender)
        request = self.client.post(
            "/api/messages/conversations/",
            {
                "participant_ids": [self.outsider.pk],
                "initial_message": "I would like to talk.",
            },
            format="json",
        )
        self.assertEqual(request.status_code, 201)
        conversation_id = request.data["id"]

        duplicate = self.client.post(
            "/api/messages/conversations/",
            {
                "participant_ids": [self.outsider.pk],
                "initial_message": "Another request.",
            },
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)

        blocked_message = self.client.post(
            f"/api/messages/conversations/{conversation_id}/messages/",
            {"content": "A second message"},
            format="json",
        )
        self.assertEqual(blocked_message.status_code, 403)

        self.authenticate_as(self.outsider)
        accepted = self.client.post(
            f"/api/messages/conversations/{conversation_id}/respond/",
            {"action": "accept"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["status"], Conversation.Status.ACCEPTED)

        initial_history = self.client.get(
            f"/api/messages/conversations/{conversation_id}/messages/"
        )
        self.assertEqual(initial_history.status_code, 200)
        self.assertEqual(initial_history.data[0]["content"], "I would like to talk.")

        self.authenticate_as(self.sender)
        allowed_message = self.client.post(
            f"/api/messages/conversations/{conversation_id}/messages/",
            {"content": "Thanks for accepting."},
            format="json",
        )
        self.assertEqual(allowed_message.status_code, 201)
        history_after_reply = self.client.get(
            f"/api/messages/conversations/{conversation_id}/messages/"
        )
        self.assertEqual(
            history_after_reply.data[0]["content"],
            "I would like to talk.",
        )

    def test_declining_blocks_new_requests(self):
        self.authenticate_as(self.sender)
        request = self.client.post(
            "/api/messages/conversations/",
            {
                "participant_ids": [self.outsider.pk],
                "initial_message": "Can we talk?",
            },
            format="json",
        )
        conversation_id = request.data["id"]

        self.authenticate_as(self.outsider)
        declined = self.client.post(
            f"/api/messages/conversations/{conversation_id}/respond/",
            {"action": "decline"},
            format="json",
        )
        self.assertEqual(declined.status_code, 200)
        self.assertEqual(declined.data["status"], Conversation.Status.DECLINED)
        self.assertTrue(
            UserBlock.objects.filter(
                blocker=self.outsider,
                blocked=self.sender,
            ).exists()
        )

        self.authenticate_as(self.sender)
        second_request = self.client.post(
            "/api/messages/conversations/",
            {
                "participant_ids": [self.outsider.pk],
                "initial_message": "A second attempt.",
            },
            format="json",
        )
        self.assertEqual(second_request.status_code, 400)

    def test_users_can_block_unblock_and_report_conversation_participants(self):
        self.authenticate_as(self.sender)
        blocked = self.client.post(
            f"/api/messages/users/{self.outsider.pk}/block/"
        )
        self.assertEqual(blocked.status_code, 200)
        self.assertEqual(
            self.client.get("/api/messages/users/blocked/").data[0]["user_id"],
            self.outsider.pk,
        )
        self.assertEqual(
            self.client.delete(
                f"/api/messages/users/{self.outsider.pk}/block/"
            ).status_code,
            204,
        )

        report = self.client.post(
            f"/api/messages/users/{self.recipient.pk}/report/",
            {
                "reported": self.recipient.pk,
                "conversation_id": self.conversation.pk,
                "reason": "Harassing messages",
            },
            format="json",
        )
        self.assertEqual(report.status_code, 201)
        self.assertEqual(report.data["status"], UserReport.Status.PENDING)

    def test_message_history_and_post_require_membership(self):
        self.authenticate_as(self.sender)
        response = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/messages/",
            {"content": "Hello"},
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["sender"], self.sender.pk)

        history = self.client.get(
            f"/api/messages/conversations/{self.conversation.pk}/messages/"
        )
        self.assertEqual(history.status_code, 200)
        self.assertEqual(len(history.data), 1)

        self.authenticate_as(self.outsider)
        forbidden = self.client.get(
            f"/api/messages/conversations/{self.conversation.pk}/messages/"
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_unread_count_is_cleared_when_conversation_is_read(self):
        Message.objects.create(
            conversation=self.conversation,
            sender=self.sender,
            content="New message",
        )
        self.authenticate_as(self.recipient)

        conversations = self.client.get("/api/messages/conversations/")
        self.assertEqual(conversations.status_code, 200)
        self.assertEqual(conversations.data[0]["unread_count"], 1)

        marked_read = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/read/"
        )
        self.assertEqual(marked_read.status_code, 204)
        self.assertTrue(
            ConversationReadState.objects.filter(
                conversation=self.conversation,
                user=self.recipient,
                last_read_at__isnull=False,
            ).exists()
        )

        conversations = self.client.get("/api/messages/conversations/")
        self.assertEqual(conversations.data[0]["unread_count"], 0)

    def test_only_conversation_participants_can_mark_it_read(self):
        self.authenticate_as(self.outsider)

        response = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/read/"
        )

        self.assertEqual(response.status_code, 404)

    def test_message_can_include_a_photo(self):
        self.authenticate_as(self.sender)
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color="blue").save(image_buffer, format="PNG")

        with TemporaryDirectory() as media_root, self.settings(
            DARWIN_USE_MINIO=False,
            MEDIA_ROOT=media_root,
            STORAGES={
                "default": {
                    "BACKEND": "django.core.files.storage.FileSystemStorage"
                },
                "staticfiles": {
                    "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
                },
            },
        ):
            response = self.client.post(
                f"/api/messages/conversations/{self.conversation.pk}/messages/",
                {
                    "image": SimpleUploadedFile(
                        "photo.png",
                        image_buffer.getvalue(),
                        content_type="image/png",
                    )
                },
                format="multipart",
            )

            self.assertEqual(response.status_code, 201)
            self.assertTrue(response.data["image"])
            message = Message.objects.get(pk=response.data["id"])
            self.assertTrue(message.image.storage.exists(message.image.name))

    def test_message_requires_text_or_photo(self):
        self.authenticate_as(self.sender)
        response = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/messages/",
            {"content": "   "},
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_blocking_prevents_messages_until_unblocked(self):
        self.authenticate_as(self.sender)
        block_response = self.client.post(
            f"/api/messages/users/{self.recipient.pk}/block/"
        )
        self.assertEqual(block_response.status_code, 200)

        blocked_message = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/messages/",
            {"content": "Can you still see this?"},
            format="json",
        )
        self.assertEqual(blocked_message.status_code, 403)

        unblock_response = self.client.delete(
            f"/api/messages/users/{self.recipient.pk}/block/"
        )
        self.assertEqual(unblock_response.status_code, 204)
        allowed_message = self.client.post(
            f"/api/messages/conversations/{self.conversation.pk}/messages/",
            {"content": "We can talk again."},
            format="json",
        )
        self.assertEqual(allowed_message.status_code, 201)

    def test_conversations_require_jwt(self):
        response = self.client.get("/api/messages/conversations/")
        self.assertEqual(response.status_code, 401)


@override_settings(CHANNEL_LAYERS=IN_MEMORY_CHANNEL_LAYERS)
class MessagingWebSocketTests(TransactionTestCase):
    def setUp(self):
        self.sender = User.objects.create_user(
            username="socket_sender",
            email="socket_sender@example.com",
            password="secure-pass-123",
        )
        self.recipient = User.objects.create_user(
            username="socket_recipient",
            email="socket_recipient@example.com",
            password="secure-pass-123",
        )
        self.outsider = User.objects.create_user(
            username="socket_outsider",
            email="socket_outsider@example.com",
            password="secure-pass-123",
        )
        self.conversation = Conversation.objects.create(created_by=self.sender)
        self.conversation.participants.add(self.sender, self.recipient)
        self.sender_token = str(RefreshToken.for_user(self.sender).access_token)
        self.outsider_token = str(RefreshToken.for_user(self.outsider).access_token)

    async def test_authenticated_member_can_send_live_message(self):
        communicator = WebsocketCommunicator(
            application,
            f"/ws/messages/{self.conversation.pk}/?token={self.sender_token}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, _ = await communicator.connect()
        self.assertTrue(connected)

        await communicator.send_json_to(
            {"type": "message", "content": "Hello over WebSocket"}
        )
        event = await communicator.receive_json_from()

        self.assertEqual(event["type"], "message")
        self.assertEqual(event["content"], "Hello over WebSocket")
        message_count = await sync_to_async(Message.objects.count)()
        self.assertEqual(message_count, 1)
        await communicator.disconnect()

    async def test_invalid_jwt_and_nonmember_are_rejected(self):
        invalid = WebsocketCommunicator(
            application,
            f"/ws/messages/{self.conversation.pk}/?token=invalid",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, close_code = await invalid.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4401)

        outsider = WebsocketCommunicator(
            application,
            f"/ws/messages/{self.conversation.pk}/?token={self.outsider_token}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, close_code = await outsider.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

    async def test_pending_request_cannot_open_websocket(self):
        pending = await sync_to_async(Conversation.objects.create)(
            created_by=self.sender,
            status=Conversation.Status.PENDING,
        )
        await sync_to_async(pending.participants.add)(self.sender, self.recipient)
        communicator = WebsocketCommunicator(
            application,
            f"/ws/messages/{pending.pk}/?token={self.sender_token}",
            headers=[(b"origin", b"http://localhost")],
        )
        connected, close_code = await communicator.connect()
        self.assertFalse(connected)
        self.assertEqual(close_code, 4403)

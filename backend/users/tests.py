from urllib.parse import parse_qs, urlsplit
from io import BytesIO
import hashlib
import os
import tempfile

from django.core import mail
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from config.media import stored_media_url

from .models import User
from .views import send_auth_email


class AuthenticationApiTests(APITestCase):
	@override_settings(DARWIN_USE_MINIO=False)
	def test_user_can_upload_avatar(self):
		user = User.objects.create_user(
			username="avatar-user",
			email="avatar@example.com",
			password="secure-pass-123",
		)
		self.client.force_authenticate(user=user)
		image_data = BytesIO()
		Image.new("RGB", (4, 4), color="blue").save(image_data, format="PNG")

		with tempfile.TemporaryDirectory() as media_root:
			with override_settings(
				MEDIA_ROOT=media_root,
				STORAGES={
					"default": {
						"BACKEND": "django.core.files.storage.FileSystemStorage",
						"OPTIONS": {"allow_overwrite": True},
					},
					"staticfiles": {
						"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
					},
				},
			):
				response = self.client.patch(
					"/api/auth/settings/",
					{
						"avatar": SimpleUploadedFile(
							"avatar.png", image_data.getvalue(), content_type="image/png"
						)
					},
					format="multipart",
				)

				self.assertEqual(response.status_code, status.HTTP_200_OK)
				user.refresh_from_db()
				digest = hashlib.sha256(image_data.getvalue()).hexdigest()
				self.assertRegex(
					user.avatar.name,
					rf"^user_avatars/{user.pk}/{digest}\.png$",
				)
				self.assertTrue(os.path.isfile(os.path.join(media_root, user.avatar.name)))
				self.assertNotIn("://", user.avatar.name)
				self.assertIn(user.avatar.name, response.data["avatar"])

				key = user.avatar.name
				repeated_image = BytesIO()
				Image.new("RGB", (4, 4), color="blue").save(
					repeated_image, format="PNG"
				)
				repeated_response = self.client.patch(
					"/api/auth/settings/",
					{
						"avatar": SimpleUploadedFile(
							"avatar.png",
							repeated_image.getvalue(),
							content_type="image/png",
						)
					},
					format="multipart",
				)

				self.assertEqual(
					repeated_response.status_code, status.HTTP_200_OK
				)
				user.refresh_from_db()
				self.assertEqual(user.avatar.name, key)

	@override_settings(DARWIN_USE_MINIO=True)
	def test_signed_media_url_is_served_through_django(self):
		from django.core.files.storage import default_storage

		content = b"image-content"
		with tempfile.TemporaryDirectory() as media_root:
			with override_settings(
				MEDIA_ROOT=media_root,
				STORAGES={
					"default": {
						"BACKEND": "django.core.files.storage.FileSystemStorage",
						"OPTIONS": {"allow_overwrite": True},
					},
					"staticfiles": {
						"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
					},
				},
			):
				storage_key = default_storage.save(
					"user_avatars/1/avatar.png", ContentFile(content)
				)
				url = stored_media_url(storage_key)
				response = self.client.get(url)

				self.assertEqual(response.status_code, status.HTTP_200_OK)
				self.assertEqual(b"".join(response.streaming_content), content)

				response = self.client.get(
					f"{reverse('stored-media')}?token=invalid-token"
				)
				self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

	@override_settings(
		EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
		DEFAULT_FROM_EMAIL="no-reply@example.com",
	)
	def test_auth_email_uses_django_email_backend_with_html_template(self):
		user = User.objects.create_user(
			username="email-user",
			email="email@example.com",
			password="secure-pass-123",
		)

		send_auth_email(user, "verify")

		message = mail.outbox[0]
		self.assertEqual(message.to, [user.email])
		self.assertEqual(message.from_email, "no-reply@example.com")
		self.assertIn("Verify my email", message.alternatives[0][0])
		self.assertIn("Welcome to DarWin", message.body)

	def test_patch_user_settings(self):
		user = User.objects.create_user(
			username="settings-user",
			email="settings@example.com",
			password="secure-pass-123",
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/settings/",
			{
				"newsletter": True,
				"language": "fr",
				"theme": "dark",
				"latitude": 36.8065,
				"longitude": 10.1815,
			},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertEqual(response.data["language"], "fr")
		self.assertEqual(response.data["theme"], "dark")
		self.assertEqual(float(response.data["latitude"]), 36.8065)
		self.assertEqual(float(response.data["longitude"]), 10.1815)
		user.refresh_from_db()
		self.assertTrue(user.newsletter)
		self.assertEqual(float(user.latitude), 36.8065)
		self.assertEqual(float(user.longitude), 10.1815)

	def test_patch_location_updates_existing_coordinates(self):
		user = User.objects.create_user(
			username="location-user",
			email="location@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/location/",
			{"latitude": 48.8566, "longitude": 2.3522},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		user.refresh_from_db()
		self.assertEqual(float(user.latitude), 48.8566)
		self.assertEqual(float(user.longitude), 2.3522)

	def test_patch_location_clears_both_coordinates(self):
		user = User.objects.create_user(
			username="clear-location-user",
			email="clear-location@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/location/",
			{"latitude": None, "longitude": None},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		user.refresh_from_db()
		self.assertIsNone(user.latitude)
		self.assertIsNone(user.longitude)

	def test_patch_location_rejects_out_of_range_coordinates(self):
		user = User.objects.create_user(
			username="invalid-location-user",
			email="invalid-location@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/location/",
			{"latitude": 91, "longitude": 181},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		user.refresh_from_db()
		self.assertEqual(float(user.latitude), 36.8065)
		self.assertEqual(float(user.longitude), 10.1815)

	def test_patch_location_rejects_more_than_nine_total_digits(self):
		user = User.objects.create_user(
			username="precision-user",
			email="precision@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/location/",
			{"latitude": "12.34567891", "longitude": "10.181500"},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		self.assertIn("no more than 9 digits in total", str(response.data))
		user.refresh_from_db()
		self.assertEqual(float(user.latitude), 36.8065)

	def test_settings_patch_rejects_more_than_nine_total_digits(self):
		user = User.objects.create_user(
			username="settings-precision-user",
			email="settings-precision@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/settings/",
			{"latitude": "12.34567891", "longitude": "10.181500"},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		self.assertIn("no more than 9 digits in total", str(response.data))

	def test_patch_newsletter_preference(self):
		user = User.objects.create_user(
			username="amina",
			email="amina@example.com",
			password="secure-pass-123",
		)
		self.client.force_authenticate(user=user)

		response = self.client.patch(
			"/api/auth/me/",
			{"newsletter": True},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertTrue(response.data["newsletter"])
		self.assertTrue(User.objects.get(pk=user.pk).newsletter)

	def test_authenticated_user_can_change_password(self):
		user = User.objects.create_user(
			username="password-user",
			email="password-user@example.com",
			password="old-secure-pass-123",
		)
		self.client.force_authenticate(user=user)

		response = self.client.post(
			"/api/auth/change-password/",
			{
				"current_password": "old-secure-pass-123",
				"new_password": "Better-new-pass-456!",
			},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		user.refresh_from_db()
		self.assertTrue(user.check_password("Better-new-pass-456!"))
		self.assertFalse(user.check_password("old-secure-pass-123"))

	def test_change_password_rejects_wrong_current_password(self):
		user = User.objects.create_user(
			username="password-user",
			email="password-user@example.com",
			password="old-secure-pass-123",
		)
		self.client.force_authenticate(user=user)

		response = self.client.post(
			"/api/auth/change-password/",
			{
				"current_password": "incorrect-password",
				"new_password": "Better-new-pass-456!",
			},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		self.assertTrue(user.check_password("old-secure-pass-123"))

	def test_change_password_applies_password_validators(self):
		user = User.objects.create_user(
			username="password-user",
			email="password-user@example.com",
			password="old-secure-pass-123",
		)
		self.client.force_authenticate(user=user)

		response = self.client.post(
			"/api/auth/change-password/",
			{
				"current_password": "old-secure-pass-123",
				"new_password": "password",
			},
			format="json",
		)

		self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
		self.assertIn("new_password", response.data)
		self.assertTrue(user.check_password("old-secure-pass-123"))

	def test_register_login_and_fetch_current_user(self):
		registration = self.client.post(
			"/api/auth/register/",
			{
				"username": "amina",
				"email": "amina@example.com",
				"phone": "+21612345678",
				"password": "secure-pass-123",
				"role": "landlord",
				"newsletter": True,
				"language": "fr",
				"theme": "dark",
				"latitude": 36.8065,
				"longitude": 10.1815,
			},
			format="json",
		)

		self.assertEqual(registration.status_code, status.HTTP_201_CREATED)
		user = User.objects.get(username="amina")
		self.assertEqual(mail.outbox[0].alternatives[0][1], "text/html")
		self.assertIn("Verify my email", mail.outbox[0].alternatives[0][0])
		self.assertTrue(user.check_password("secure-pass-123"))
		self.assertTrue(user.newsletter)
		self.assertEqual(user.language, "fr")
		self.assertEqual(user.theme, "dark")
		self.assertEqual(float(user.latitude), 36.8065)
		self.assertEqual(float(user.longitude), 10.1815)

		login = self.client.post(
			"/api/auth/login/",
			{"email": "AMINA@example.com", "password": "secure-pass-123"},
			format="json",
		)

		self.assertEqual(login.status_code, status.HTTP_200_OK)
		self.assertIn("access", login.data)
		self.assertIn("refresh", login.data)
		self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
		me = self.client.get("/api/auth/me/")

		self.assertEqual(me.status_code, status.HTTP_200_OK)
		self.assertEqual(
			me.data,
			{
				"id": user.id,
				"username": "amina",
				"email": "amina@example.com",
				"phone": "+21612345678",
				"role": "landlord",
				"newsletter": True,
				"language": "fr",
				"theme": "dark",
				"latitude": "36.806500",
				"longitude": "10.181500",
				"avatar": None,
			},
		)

		refreshed = self.client.post(
			"/api/auth/token/refresh/",
			{"refresh": login.data["refresh"]},
			format="json",
		)
		self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
		self.assertIn("access", refreshed.data)

		self.client.credentials(
			HTTP_AUTHORIZATION=f"Bearer {refreshed.data['access']}"
		)
		refreshed_me = self.client.get("/api/auth/me/")
		self.assertEqual(refreshed_me.status_code, status.HTTP_200_OK)

	@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
	def test_verification_and_password_reset_use_links(self):
		registration = self.client.post(
			"/api/auth/register/",
			{
				"username": "amina",
				"email": "amina@example.com",
				"password": "secure-pass-123",
				"role": "client",
			},
			format="json",
		)
		self.assertEqual(registration.status_code, status.HTTP_201_CREATED)
		user = User.objects.get(username="amina")

		verification_url = self._email_query_url("Verify your DarWin email address")
		verification_query = parse_qs(urlsplit(verification_url).query)
		verification = self.client.get(
			"/api/auth/verify-email/",
			{
				"uid": verification_query["uid"][0],
				"token": verification_query["token"][0],
			},
		)
		self.assertEqual(verification.status_code, status.HTTP_200_OK)
		self.assertTrue(User.objects.get(pk=user.pk).is_email_verified)

		reset_request = self.client.post(
			"/api/auth/password-reset/",
			{"email": "amina@example.com"},
			format="json",
		)
		self.assertEqual(reset_request.status_code, status.HTTP_200_OK)
		reset_url = self._email_query_url("Reset your DarWin password")
		reset_email = next(
			message
			for message in mail.outbox
			if message.subject == "Reset your DarWin password"
		)
		self.assertEqual(reset_email.alternatives[0][1], "text/html")
		self.assertIn("Reset my password", reset_email.alternatives[0][0])
		reset_query = parse_qs(urlsplit(reset_url).query)
		reset = self.client.post(
			"/api/auth/password-reset/confirm/",
			{
				"uid": reset_query["uid"][0],
				"token": reset_query["token"][0],
				"password": "new-secure-pass-123",
			},
			format="json",
		)
		self.assertEqual(reset.status_code, status.HTTP_200_OK)
		self.assertTrue(
			User.objects.get(pk=user.pk).check_password("new-secure-pass-123")
		)

	def _email_query_url(self, subject):
		message = next(message for message in mail.outbox if message.subject == subject)
		return message.body.splitlines()[2]
from django.test import TestCase

# Create your tests here.


class NearbyUsersApiTests(APITestCase):
	def setUp(self):
		self.viewer = User.objects.create_user(
			username="viewer",
			email="viewer@example.com",
			password="secure-pass-123",
			latitude=36.8065,
			longitude=10.1815,
		)
		self.nearby = User.objects.create_user(
			username="nearby",
			email="nearby@example.com",
			password="secure-pass-123",
			latitude=36.8565,
			longitude=10.1815,
		)
		User.objects.create_user(
			username="distant",
			email="distant@example.com",
			password="secure-pass-123",
			latitude=37.0065,
			longitude=10.1815,
		)
		self.client.force_authenticate(user=self.viewer)

	def test_returns_only_active_profiles_within_ten_kilometers(self):
		response = self.client.get("/api/users/nearby/")

		self.assertEqual(response.status_code, status.HTTP_200_OK)
		self.assertEqual(response.data["radius_km"], 10)
		self.assertEqual([user["id"] for user in response.data["users"]], [self.nearby.pk])
		self.assertNotIn("email", response.data["users"][0])
		self.assertNotIn("phone", response.data["users"][0])

	def test_requires_authentication(self):
		self.client.force_authenticate(user=None)

		response = self.client.get("/api/users/nearby/")

		self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

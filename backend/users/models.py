from pathlib import Path
import hashlib

from django.contrib.auth.models import AbstractUser
from django.db import models


def avatar_upload_path(instance, filename):
	uploaded_file = instance.avatar.file
	digest = hashlib.sha256()
	uploaded_file.seek(0)
	try:
		for chunk in uploaded_file.chunks():
			digest.update(chunk)
	finally:
		uploaded_file.seek(0)

	extension = Path(filename).suffix.lower()
	if extension not in {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}:
		extension = ".img"
	return f"user_avatars/{instance.pk}/{digest.hexdigest()}{extension}"


class User(AbstractUser):
	class Role(models.TextChoices):
		CLIENT = "client", "Client"
		LANDLORD = "landlord", "Landlord"

	email = models.EmailField(unique=True)
	is_email_verified = models.BooleanField(default=False)
	newsletter = models.BooleanField(default=False)
	language = models.CharField(max_length=10, default="en")
	theme = models.CharField(max_length=20, default="light")
	latitude = models.DecimalField(
		max_digits=9, decimal_places=6, null=True, blank=True
	)
	longitude = models.DecimalField(
		max_digits=9, decimal_places=6, null=True, blank=True
	)
	avatar = models.ImageField(upload_to=avatar_upload_path, blank=True)
	phone = models.CharField(max_length=30, blank=True)
	role = models.CharField(max_length=20, choices=Role.choices, default=Role.CLIENT)

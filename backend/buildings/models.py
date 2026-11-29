from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField


class Building(models.Model):
    landlord = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="buildings",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    address = models.CharField(max_length=500)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)

    def __str__(self):
        return self.title


class BuildingPhoto(models.Model):
    ROOM_CATEGORIES = (
        ("balcony", "Balcony"),
        ("bathroom", "Bathroom"),
        ("bedroom", "Bedroom"),
        ("exterior", "Exterior"),
        ("kitchen", "Kitchen"),
        ("living_room", "Living room"),
        ("other", "Other"),
    )

    building = models.ForeignKey(
        Building,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    sha256 = models.CharField(max_length=64)
    storage_key = models.CharField(max_length=500)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    room_category = models.CharField(
        max_length=32,
        choices=ROOM_CATEGORIES,
        blank=True,
    )
    room_confidence = models.FloatField(null=True, blank=True)
    brightness = models.FloatField(null=True, blank=True)
    quality_score = models.FloatField(null=True, blank=True)
    quality_warnings = models.JSONField(default=list, blank=True)
    embedding = VectorField(dimensions=576, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("building", "sha256"),
                name="unique_building_photo_sha256",
            ),
        ]
        indexes = [
            HnswIndex(
                name="buildingphoto_embedding_hnsw",
                fields=("embedding",),
                opclasses=("vector_cosine_ops",),
            ),
        ]

    def __str__(self):
        return self.sha256


class AssistantConversation(models.Model):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="darwin_assistant_conversations",
    )
    title = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-updated_at", "-pk")

    def __str__(self):
        return self.title


class AssistantMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        COMPLETE = "complete", "Complete"
        FAILED = "failed", "Failed"

    conversation = models.ForeignKey(
        AssistantConversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField(max_length=8000, blank=True)
    recommendations = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.COMPLETE,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("created_at", "pk")

    def __str__(self):
        return f"{self.role} message in assistant conversation {self.conversation_id}"

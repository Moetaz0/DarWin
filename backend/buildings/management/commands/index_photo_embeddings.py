from django.core.management.base import BaseCommand

from buildings.models import BuildingPhoto
from buildings.services import ensure_photo_embedding


class Command(BaseCommand):
    help = "Compute and store embeddings for existing listing photos."

    def handle(self, *args, **options):
        photos = BuildingPhoto.objects.filter(embedding__isnull=True).order_by("pk")
        total = photos.count()
        for index, photo in enumerate(photos.iterator(), start=1):
            ensure_photo_embedding(photo)
            self.stdout.write(f"Indexed photo {index}/{total}: {photo.pk}")
        self.stdout.write(self.style.SUCCESS(f"Indexed {total} listing photos."))

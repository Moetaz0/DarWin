from django.contrib import admin

from .models import Building, BuildingPhoto


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("title", "landlord", "address", "created_at")
    list_filter = ("landlord",)
    search_fields = ("title", "address", "landlord__username")


@admin.register(BuildingPhoto)
class BuildingPhotoAdmin(admin.ModelAdmin):
    list_display = ("building", "sha256", "created_at")
    search_fields = ("sha256", "original_name")

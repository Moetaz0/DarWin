import hashlib
import json
import logging
import math
import re
from collections import Counter
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Count, Q
from pgvector.django import CosineDistance
from rest_framework.exceptions import APIException, ValidationError

from .models import Building, BuildingPhoto

logger = logging.getLogger(__name__)

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
MAX_PHOTO_SIZE = 10 * 1024 * 1024
EMBEDDING_DIMENSIONS = 576
ROOM_CATEGORIES = {
    "balcony",
    "bathroom",
    "bedroom",
    "exterior",
    "kitchen",
    "living_room",
    "other",
}
BUILDING_DESCRIPTION_PROMPTS = {
    "en": (
        "Write a concise, appealing rental listing description in English using "
        "only the verified facts below. Do not invent size, price, amenities, "
        "availability or location details. Return only the description.\n"
        "Facts: {facts}"
    ),
    "fr": (
        "Rédigez une description courte et attrayante de ce logement en français, "
        "en utilisant uniquement les faits vérifiés ci-dessous. N'inventez ni "
        "surface, ni prix, ni équipements, ni disponibilité, ni détails de "
        "localisation. Renvoyez uniquement la description.\n"
        "Faits : {facts}"
    ),
    "ar": (
        "اكتب وصفًا قصيرًا وجذابًا لهذا السكن للإيجار باللغة العربية، باستخدام "
        "الحقائق المؤكدة أدناه فقط. لا تخترع المساحة أو السعر أو المرافق أو "
        "التوفر أو تفاصيل الموقع. أعد الوصف فقط.\n"
        "الحقائق: {facts}"
    ),
}
ASSISTANT_BROWSE_TERMS = {
    "home",
    "homes",
    "house",
    "houses",
    "listing",
    "listings",
    "apartment",
    "apartments",
    "rent",
    "rentals",
    "logement",
    "logements",
    "maison",
    "maisons",
    "منزل",
    "منازل",
    "شقة",
    "شقق",
    "recommend",
    "recommendation",
    "recommand",
    "recommande",
    "suggest",
    "suggestion",
    "find",
    "show",
    "options",
    "option",
    "recommendation",
    "trouve",
    "trouver",
    "proposer",
    "اقتراح",
    "اقترح",
    "أوصي",
    "عرض",
}
ASSISTANT_STOP_WORDS = {
    "and",
    "are",
    "can",
    "for",
    "from",
    "how",
    "me",
    "the",
    "there",
    "what",
    "where",
    "with",
    "your",
    "under",
    "budget",
    "good",
    "best",
    "best",
    "some",
    "that",
    "dans",
    "des",
    "est",
    "les",
    "pour",
    "une",
    "avec",
    "have",
    "for",
    "i",
    "the",
    "me",
    "please",
    "من",
    "في",
    "هل",
}


class PhotoAnalysisUnavailable(APIException):
    status_code = 503
    default_detail = "Photo analysis is unavailable. Try again later."
    default_code = "photo_analysis_unavailable"


class AssistantServiceUnavailable(APIException):
    status_code = 503
    default_detail = "The local DarWin assistant is unavailable. Try again later."
    default_code = "assistant_service_unavailable"


def _normalize_ml_health(payload: dict, status_code: int = 200) -> dict:
    if not isinstance(payload, dict):
        payload = {}
    status = payload.get("status")
    if status not in {"healthy", "degraded", "unavailable"}:
        status = "healthy" if status_code < 400 else "degraded"
    return {
        "status": status,
        "service": payload.get("service") or "darwin-ai",
        "redis": payload.get("redis") or "unknown",
        "celery_worker": payload.get("celery_worker") or "unknown",
        "detail": payload.get("detail") or "",
    }


def get_ml_service_health(use_cache: bool = True) -> dict:
    """Interroge /health du service ML sans laisser passer une panne silencieuse."""
    cache_key = "darwin:ml-service-health"
    if use_cache:
        cached = cache.get(cache_key)
        if isinstance(cached, dict):
            return cached

    request = Request(f"{settings.DARWIN_ML_SERVICE_URL}/health")
    timeout = getattr(settings, "DARWIN_ML_HEALTH_TIMEOUT_SECONDS", 3)
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            status_code = getattr(
                response,
                "status",
                getattr(response, "code", 200),
            )
    except HTTPError as error:
        # /health répond 503 avec un corps JSON quand Redis ou le worker ML
        # est indisponible : on conserve ce diagnostic au lieu de le perdre.
        status_code = error.code
        try:
            payload = json.loads(error.read().decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError, OSError):
            payload = {"detail": f"ML service returned HTTP {error.code}."}
    except (URLError, TimeoutError, OSError) as error:
        status_code = 503
        payload = {
            "status": "unavailable",
            "detail": str(error) or "ML service is unreachable.",
        }
    else:
        try:
            payload = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = {"detail": "ML health endpoint returned invalid JSON."}

    status = _normalize_ml_health(payload, status_code)
    cache.set(
        cache_key,
        status,
        getattr(settings, "DARWIN_ML_HEALTH_CACHE_SECONDS", 10),
    )
    return status


def is_ml_service_healthy(status: dict) -> bool:
    return isinstance(status, dict) and status.get("status") == "healthy"


def ml_health_summary(status: dict) -> str:
    """Résumé lisible pour les messages Django Admin et les logs."""
    if is_ml_service_healthy(status):
        return "opérationnel"

    reasons = []
    detail = status.get("detail")
    if status.get("status") == "unavailable":
        suffix = f" ({detail})" if detail else ""
        reasons.append(f"service ML injoignable{suffix}")
    if status.get("redis") == "unavailable":
        reasons.append("Redis ML indisponible")
    if status.get("celery_worker") == "unavailable":
        reasons.append("worker ML indisponible")
    if detail and not reasons:
        reasons.append(str(detail))
    return "; ".join(reasons) or "service ML dégradé"


def _request_assistant_service(path: str, body: bytes, content_type: str) -> dict:
    request = Request(
        f"{settings.DARWIN_ML_SERVICE_URL}{path}",
        data=body,
        headers={"Content-Type": content_type},
        method="POST",
    )
    try:
        with urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code < 500:
            try:
                detail = json.loads(error.read().decode("utf-8")).get(
                    "detail",
                    "The assistant request was rejected.",
                )
            except (UnicodeDecodeError, json.JSONDecodeError):
                detail = "The assistant request was rejected."
            raise ValidationError({"assistant": detail}) from error
        raise AssistantServiceUnavailable(
            f"The local assistant failed with HTTP {error.code}."
        ) from error
    except (URLError, TimeoutError, OSError) as error:
        raise AssistantServiceUnavailable() from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise AssistantServiceUnavailable(
            "The local assistant returned an invalid response."
        ) from error

    if not isinstance(result, dict):
        raise AssistantServiceUnavailable(
            "The local assistant returned an invalid response."
        )
    return result


def ask_local_assistant(message: str, history: list[dict]) -> dict:
    terms = list(dict.fromkeys(
        term
        for term in re.findall(r"[^\W_]{3,}", message.casefold())
        if term not in ASSISTANT_STOP_WORDS
    ))[:8]
    search_terms = [
        term for term in terms if term not in ASSISTANT_BROWSE_TERMS
    ]
    query = Q()
    for term in search_terms:
        query |= (
            Q(title__icontains=term)
            | Q(address__icontains=term)
            | Q(description__icontains=term)
            | Q(photos__room_category__icontains=term)
        )

    if search_terms:
        buildings = (
            Building.objects.filter(query)
            .order_by("-created_at")
            .distinct()[:6]
        )
    elif any(term in ASSISTANT_BROWSE_TERMS for term in terms):
        buildings = (
            Building.objects.order_by("-created_at")
            [:6]
        )
    else:
        buildings = []

    if isinstance(buildings, list):
        building_rows = []
    else:
        building_rows = list(
            buildings.values(
                "id",
                "title",
                "address",
                "description",
                "latitude",
                "longitude",
            )
        )
    room_categories_by_building = {}
    room_counts_by_building = {}
    if building_rows:
        photo_rows = (
            BuildingPhoto.objects.filter(
                building_id__in=[
                    building["id"]
                    for building in building_rows
                ],
                room_category__gt="",
            )
            .values("building_id", "room_category")
            .annotate(photo_count=Count("pk"))
        )
        for photo in photo_rows:
            room_categories_by_building.setdefault(
                photo["building_id"],
                set(),
            ).add(photo["room_category"])
            room_counts_by_building.setdefault(
                photo["building_id"],
                {},
            )[photo["room_category"]] = photo["photo_count"]

    listings = [
        {
            "id": building["id"],
            "title": building["title"],
            "address": building["address"],
            "description": building["description"][:500],
            "room_categories": sorted(
                room_categories_by_building.get(building["id"], set())
            ),
            "room_counts": {
                category: count
                for category, count in sorted(
                    room_counts_by_building.get(building["id"], {}).items()
                )
            },
            "latitude": str(building["latitude"]),
            "longitude": str(building["longitude"]),
        }
        for building in building_rows
    ]
    payload = json.dumps(
        {
            "message": message,
            "history": history[-8:],
            "listings": listings,
        }
    ).encode("utf-8")
    result = _request_assistant_service(
        "/assistant/chat",
        payload,
        "application/json",
    )
    if not isinstance(result, dict):
        return result
    result["recommendations"] = [
        {
            "id": listing["id"],
            "title": listing["title"],
            "address": listing["address"],
            "description": listing["description"][:300],
            "room_categories": listing["room_categories"],
            "room_counts": listing["room_counts"],
            "latitude": listing["latitude"],
            "longitude": listing["longitude"],
        }
        for listing in listings[:3]
    ]
    return result


def describe_room_with_local_model(
    image_bytes: bytes,
    content_type: str,
    language: str,
) -> dict:
    return _request_assistant_service(
        f"/assistant/describe-room?{urlencode({'language': language})}",
        image_bytes,
        content_type,
    )


def compose_building_description(
    building: Building,
    language: str | None = None,
) -> str:
    """Compose la description d'un logement à partir des photos analysées."""
    language = (language or building.landlord.language or "en").split("-")[0]
    if language not in BUILDING_DESCRIPTION_PROMPTS:
        language = "en"

    room_counts = Counter(
        building.photos.filter(room_category__gt="").values_list(
            "room_category", flat=True
        )
    )
    facts = []
    best_photos = (
        building.photos.filter(room_category__gt="")
        .order_by("-quality_score", "-room_confidence")[:4]
    )
    for photo in best_photos:
        try:
            with default_storage.open(photo.storage_key, "rb") as image_file:
                room_description = describe_room_with_local_model(
                    image_file.read(),
                    photo.content_type,
                    language,
                )
            category = room_description.get("room_category") or photo.room_category
            description = room_description.get("description")
            if isinstance(description, str) and description.strip():
                facts.append(f"{category}: {description.strip()[:300]}")
        except Exception:
            logger.exception(
                "Could not describe photo %s for building %s.",
                photo.pk,
                building.pk,
            )
            continue

    if not facts:
        facts = [
            f"{count} {category}" for category, count in sorted(room_counts.items())
        ]
    if not facts:
        facts = ["Title and address are the only verified facts."]

    listing = {
        "id": building.pk,
        "title": building.title[:255],
        "address": building.address[:500],
        "description": "",
        "room_categories": sorted(room_counts)[:7],
        "room_counts": dict(room_counts),
        "latitude": str(building.latitude),
        "longitude": str(building.longitude),
    }
    payload = json.dumps(
        {
            "message": BUILDING_DESCRIPTION_PROMPTS[language].format(
                facts=" ; ".join(facts)
            ),
            "history": [],
            "listings": [listing],
        },
        ensure_ascii=False,
    ).encode("utf-8")
    result = _request_assistant_service(
        "/assistant/chat",
        payload,
        "application/json",
    )
    reply = result.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise AssistantServiceUnavailable(
            "The local assistant returned an empty building description."
        )
    return reply.strip()[:1200]


def analyze_photo_with_ml(image_bytes: bytes, content_type: str) -> dict:
    request = Request(
        f"{settings.DARWIN_ML_SERVICE_URL}/analyze-photo",
        data=image_bytes,
        headers={"Content-Type": content_type},
        method="POST",
    )
    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code == 400:
            raise ValidationError({"photos": "The uploaded image is invalid."}) from error
        raise PhotoAnalysisUnavailable() from error
    except (URLError, TimeoutError, OSError) as error:
        raise PhotoAnalysisUnavailable() from error
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise PhotoAnalysisUnavailable(
            "The photo analysis service returned an invalid response."
        ) from error

    if not isinstance(result, dict):
        raise PhotoAnalysisUnavailable(
            "The photo analysis service returned an invalid response."
        )

    category = result.get("room_category")
    confidence = result.get("room_confidence")
    brightness = result.get("brightness")
    quality_score = result.get("quality_score")
    warnings = result.get("quality_warnings")
    embedding = result.get("image_embedding")
    scores = (confidence, brightness, quality_score)
    if (
        not isinstance(category, str)
        or category not in ROOM_CATEGORIES
        or any(
            not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 0 <= score <= 1
            for score in scores
        )
        or not isinstance(warnings, list)
        or any(not isinstance(warning, str) for warning in warnings)
        or not isinstance(embedding, list)
        or len(embedding) != EMBEDDING_DIMENSIONS
        or any(
            not isinstance(value, (int, float)) or not math.isfinite(value)
            for value in embedding
        )
    ):
        raise PhotoAnalysisUnavailable(
            "The photo analysis service returned an invalid response."
        )
    return result


@transaction.atomic
def add_photos(building: Building, files):
    seen_hashes = set(
        BuildingPhoto.objects.filter(building=building).values_list("sha256", flat=True)
    )
    pending_photos = []
    for uploaded_file in files:
        if uploaded_file.content_type not in ALLOWED_IMAGE_TYPES:
            raise ValidationError(
                {"photos": f"{uploaded_file.name} is not a supported image type."}
            )
        if uploaded_file.size > MAX_PHOTO_SIZE:
            raise ValidationError({"photos": f"{uploaded_file.name} exceeds the 10 MB limit."})

        image_bytes = uploaded_file.read()
        digest = hashlib.sha256(image_bytes).hexdigest()
        uploaded_file.seek(0)
        if digest in seen_hashes:
            continue
        seen_hashes.add(digest)

        analysis = analyze_photo_with_ml(image_bytes, uploaded_file.content_type)
        suffix = Path(uploaded_file.name).suffix.lower()
        storage_key = f"buildings/{building.pk}/{digest}{suffix}"
        pending_photos.append((uploaded_file, digest, storage_key, analysis))

    for uploaded_file, digest, storage_key, analysis in pending_photos:
        if not default_storage.exists(storage_key):
            default_storage.save(storage_key, uploaded_file)
        BuildingPhoto.objects.create(
            building=building,
            sha256=digest,
            storage_key=storage_key,
            original_name=uploaded_file.name,
            content_type=uploaded_file.content_type,
            room_category=analysis["room_category"],
            room_confidence=analysis["room_confidence"],
            brightness=analysis["brightness"],
            quality_score=analysis["quality_score"],
            quality_warnings=analysis["quality_warnings"],
            embedding=analysis["image_embedding"],
        )


def ensure_photo_embedding(photo: BuildingPhoto) -> list[float]:
    if photo.embedding is not None:
        return list(photo.embedding)

    with default_storage.open(photo.storage_key, "rb") as image_file:
        analysis = analyze_photo_with_ml(
            image_file.read(),
            photo.content_type,
        )
    photo.room_category = analysis["room_category"]
    photo.room_confidence = analysis["room_confidence"]
    photo.brightness = analysis["brightness"]
    photo.quality_score = analysis["quality_score"]
    photo.quality_warnings = analysis["quality_warnings"]
    photo.embedding = analysis["image_embedding"]
    photo.save(
        update_fields=(
            "room_category",
            "room_confidence",
            "brightness",
            "quality_score",
            "quality_warnings",
            "embedding",
        )
    )
    return list(photo.embedding)


def find_similar_buildings(
    embedding: list[float],
    exclude_building_id: int | None = None,
    limit: int = 12,
) -> list[dict]:
    matches = BuildingPhoto.objects.filter(embedding__isnull=False)
    if exclude_building_id is not None:
        matches = matches.exclude(building_id=exclude_building_id)

    nearest_photos = matches.annotate(
        distance=CosineDistance("embedding", embedding),
    ).order_by("distance")

    matches_by_building = {}
    for photo in nearest_photos.iterator(chunk_size=200):
        if photo.building_id in matches_by_building:
            continue
        matches_by_building[photo.building_id] = (photo, float(photo.distance))
        if len(matches_by_building) == limit:
            break

    buildings = Building.objects.filter(
        pk__in=matches_by_building
    ).prefetch_related("photos")
    buildings_by_id = {building.pk: building for building in buildings}
    return [
        {
            "building": buildings_by_id[building_id],
            "photo": matches_by_building[building_id][0],
            "similarity_score": round(
                max(0.0, min(1.0, 1.0 - matches_by_building[building_id][1])),
                4,
            ),
        }
        for building_id, (_, distance) in sorted(
            matches_by_building.items(),
            key=lambda item: item[1][1],
        )
        if building_id in buildings_by_id
    ]


@transaction.atomic
def remove_photos(building: Building, photo_ids):
    photos = BuildingPhoto.objects.filter(building=building, id__in=photo_ids)
    for photo in photos:
        default_storage.delete(photo.storage_key)
    photos.delete()

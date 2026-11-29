import mimetypes
from urllib.parse import urlencode

from django.conf import settings
from django.core import signing
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.urls import reverse
from django.views.decorators.http import require_GET


MEDIA_URL_MAX_AGE = 3600
MEDIA_URL_SALT = "darwin-stored-media"


def stored_media_url(storage_key, request=None):
    if settings.DARWIN_USE_MINIO:
        token = signing.dumps(storage_key, salt=MEDIA_URL_SALT)
        url = f"{reverse('stored-media')}?{urlencode({'token': token})}"
    else:
        url = default_storage.url(storage_key)

    return request.build_absolute_uri(url) if request else url


@require_GET
def stored_media(request):
    token = request.GET.get("token")
    if not token:
        return HttpResponseForbidden()

    try:
        storage_key = signing.loads(
            token, salt=MEDIA_URL_SALT, max_age=MEDIA_URL_MAX_AGE
        )
    except signing.BadSignature:
        return HttpResponseForbidden()

    if not isinstance(storage_key, str) or not default_storage.exists(storage_key):
        raise Http404

    response = FileResponse(
        default_storage.open(storage_key, "rb"),
        content_type=mimetypes.guess_type(storage_key)[0] or "application/octet-stream",
    )
    response["Cache-Control"] = f"private, max-age={MEDIA_URL_MAX_AGE}"
    response["X-Content-Type-Options"] = "nosniff"
    return response

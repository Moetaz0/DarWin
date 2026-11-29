# DarWin

## Run the backend with MinIO

On Windows, run Django in the Compose network so it can reach MinIO directly:

```powershell
docker compose up --build -d backend celery-worker
docker compose logs -f backend
```

The backend applies pending Django migrations before starting Daphne.
The backend is available at `http://localhost:8000`. Compose initializes the
MinIO bucket before starting Django and routes storage requests over the
internal Docker network. Image links are signed and served through Django so
the browser does not need to resolve MinIO's internal Docker hostname.
PostgreSQL remains on the host and is reached through `host.docker.internal`.
The Celery worker consumes AI assistant jobs from Redis, and the same Redis
service backs Django Channels for live conversation updates.

Open the MinIO Console at `http://localhost:19001`. Sign in with
`MINIO_ROOT_USER` and `MINIO_ROOT_PASSWORD` from `.env`.

## Authentication email configuration

The backend sends email-verification and password-reset links through Brevo SMTP
when SMTP settings are configured. Set these environment variables before
starting Django:

```text
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp-relay.brevo.com
EMAIL_PORT=587
EMAIL_HOST_USER=bd9220001@smtp-brevo.com
EMAIL_HOST_PASSWORD=<your Brevo SMTP key>
EMAIL_USE_TLS=true
DEFAULT_FROM_EMAIL=<a verified sender address>
FRONTEND_URL=http://localhost:5173
```

Never commit `EMAIL_HOST_PASSWORD`. Without `EMAIL_BACKEND` configured, local
development uses Django's console email backend.

The authentication endpoints are:

- `POST /api/auth/register/` — creates the account and sends a verification link.
- `PATCH /api/auth/location/` with `{"latitude": 36.8065, "longitude": 10.1815}` —
  saves or replaces both coordinates for the authenticated user. Send both
  values as `null` to clear the saved location.
- `GET /api/auth/verify-email/?uid=<uid>&token=<token>` — consumes the generated
  verification link.
- `POST /api/auth/password-reset/` with `{"email": "..."}` — sends a reset link.
- `POST /api/auth/password-reset/confirm/` with `{"uid": "...", "token": "...",
  "password": "..."}` — sets the new password.

## Buildings API

Landlords can manage their buildings through `/api/buildings/`. Clients can
read buildings but cannot create, update, or delete them.

Create a building with `multipart/form-data`:

```text
POST /api/buildings/
Authorization: Bearer <access-token>
title=Sunny apartment
description=A central apartment
address=1 Main Street
latitude=36.806500
longitude=10.181500
photos=<image file>
```

Multiple `photos` fields are accepted. Each image is stored through Django's
default storage backend (MinIO when `DARWIN_USE_MINIO=true`) under a
SHA-256-derived object key. The response includes each photo's 64-character
`sha256` reference and storage URL. Duplicate images for the same building are
ignored. Photos must be JPEG, PNG, WebP, or GIF and are limited to 10 MB each.

To add photos, send them in an update request. To remove existing photos,
include one or more `remove_photo_ids` fields in a `PATCH` request.

## Django admin: queue ML analysis for a building

A superuser can create a building at `/admin/buildings/building/add/`. Saving a
new building automatically queues `buildings.tasks.analyze_building_photos` on
the Redis-backed Celery broker. The worker calls the ML service's
`/analyze-photo` endpoint for every photo that still has no embedding, then
stores the room category, brightness, quality signals and 576-dimension vector.
The "Photos analysées" column shows how many photos are complete. The same job
also writes an AI-generated description into `Building.description` when the
field is empty, using photo captions and the landlord's language.

To re-run analysis for pending photos, select one or more buildings in
`/admin/buildings/building/` and choose **Lancer l'analyse ML via Celery/Redis**.
Choose **Régénérer la description via le service ML** to overwrite an existing
description. If Redis or the worker is unavailable, the building is still saved
and Django Admin displays a warning inviting you to rerun the action later.

### ML health gate

Before queueing any of those jobs, Django calls the ML service's `GET /health`
endpoint. The endpoint reports both Redis and the ML Celery worker; if either is
unavailable, no job is queued and Django Admin shows the precise reason in the
**État ML** column and in the action message. The probe is cached for 10 seconds
for list rendering, but the enforcement check is always fresh.

If the service becomes degraded after a job was queued, the backend Celery task
does not call the failing endpoints: it retries up to two times, 60 seconds
apart, and ends with a visible `RETRY`/`FAILURE` state instead of silently
logging photo-level errors. Tune this with `DARWIN_ML_HEALTH_TIMEOUT_SECONDS`,
`DARWIN_ML_HEALTH_CACHE_SECONDS`, and `DARWIN_ML_HEALTH_RETRY_DELAY_SECONDS`.

Keep the worker running while using the admin flow:

```powershell
docker compose up -d redis celery-worker
docker compose logs -f celery-worker
```

When running Django outside Compose, keep Redis running and start the worker as
described in the assistant section below. The ML service must be reachable at
`DARWIN_ML_SERVICE_URL` (default `http://127.0.0.1:8001`).

## Real-time messaging

The backend runs through Daphne (ASGI) to support HTTP and WebSocket traffic.
Start local Redis, apply migrations, then start the server:

```powershell
docker compose up -d redis
cd backend
.\my_venv\Scripts\python.exe manage.py migrate
.\my_venv\Scripts\daphne.exe -b 127.0.0.1 -p 8000 config.asgi:application
```

In the REST API, authenticate with the JWT returned by `POST /api/auth/login/`:

- `GET /api/messages/conversations/` — list your conversations.
- `POST /api/messages/conversations/` — create a conversation with
  `{"title":"Booking","participant_ids":[2],"initial_message":"I'd like to talk."}`.
  The authenticated user is added automatically. This creates a pending
  request, not an accepted conversation.
- `POST /api/messages/conversations/<id>/respond/` with
  `{"action":"accept"}` or `{"action":"decline"}` — only the recipient can
  respond. Declining also blocks the requester from contacting the recipient.
- `GET /api/messages/conversations/<id>/messages/` — read message history.
- `POST /api/messages/conversations/<id>/messages/` — send a message with
  `{"content":"Hello"}` after the request is accepted.
- `POST /api/messages/users/<user-id>/block/` and
  `DELETE /api/messages/users/<user-id>/block/` — block or unblock a user.
- `GET /api/messages/users/blocked/` — list users you blocked.
- `POST /api/messages/users/<user-id>/report/` — report a user, with
  `{"reported":<user-id>,"conversation_id":<id>,"reason":"..."}`. Reports are
  available to administrators in Django Admin for review.

For live updates, connect to
`ws://127.0.0.1:8000/ws/messages/<conversation-id>/?token=<access-token>`.
Send JSON such as `{"type":"message","content":"Hello"}`. New messages are
saved and broadcast to connected participants. Only conversation participants
can read its history or join its WebSocket after the request has been accepted.
Blocked users cannot exchange messages or receive live messages. Requests can
be sent to any registered user; there is no building-based neighbor restriction.
Use `wss://` in production; query
string tokens may be recorded by proxies and server logs.

## Saved AI assistant conversations

The assistant saves each user's conversations and messages. A new conversation
or follow-up message is accepted with HTTP `202` and queued for the Celery
worker; completed or failed replies are saved and broadcast through Channels.
The UI also refreshes pending messages from the REST API if a WebSocket is
unavailable.

- `GET /api/assistant/conversations/` — list your saved conversations.
- `POST /api/assistant/conversations/` with `{"message":"..."}` — start a
  conversation and queue its first reply.
- `GET /api/assistant/conversations/<id>/messages/` — load saved messages.
- `POST /api/assistant/conversations/<id>/messages/` with `{"message":"..."}` —
  queue a follow-up when no reply is pending.
- `DELETE /api/assistant/conversations/<id>/` — permanently delete one of your
  saved conversations and its messages.
- `ws://127.0.0.1:8000/ws/assistant/<id>/?token=<access-token>` — receive
  assistant reply updates for a conversation you own.

When running Django outside Compose, keep Redis running and start the worker in
a separate PowerShell window:

```powershell
cd backend
.\my_venv\Scripts\celery.exe -A config worker --loglevel=INFO --pool=solo
```

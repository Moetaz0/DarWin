from copy import deepcopy

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from darwin_ml.api.routes import assistant_router, duplicate_router, router


def create_app() -> FastAPI:
    application = FastAPI(
        title="DarWin AI Photo Analysis API",
        version="1.0.0",
    )
    application.include_router(router)
    application.include_router(duplicate_router)
    application.include_router(assistant_router)
    return application


def _swagger_binary_compatibility(schema: dict) -> dict:
    """Expose multipart uploads as binary strings for Swagger UI."""
    normalized = deepcopy(schema)
    for component in normalized.get("components", {}).get("schemas", {}).values():
        properties = component.get("properties", {})
        for property_schema in properties.values():
            candidates = [property_schema]
            if property_schema.get("type") == "array":
                candidates.append(property_schema.get("items", {}))
            for candidate in candidates:
                if candidate.get("contentMediaType") == "application/octet-stream":
                    candidate.pop("contentMediaType", None)
                    candidate["format"] = "binary"
    return normalized


def custom_openapi(application: FastAPI) -> dict:
    if application.openapi_schema:
        return application.openapi_schema
    schema = get_openapi(
        title=application.title,
        version=application.version,
        routes=application.routes,
    )
    application.openapi_schema = _swagger_binary_compatibility(schema)
    return application.openapi_schema


app = create_app()
app.openapi = lambda: custom_openapi(app)

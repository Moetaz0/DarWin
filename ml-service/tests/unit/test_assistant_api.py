from fastapi.testclient import TestClient

from darwin_ml.api import routes
from darwin_ml.api.main import app


def test_assistant_chat_accepts_history_and_listing_context(monkeypatch):
    monkeypatch.setattr(
        routes,
        "answer_darwin_question",
        lambda message, history, listings: f"{message}:{len(history)}:{len(listings)}",
    )
    response = TestClient(app).post(
        "/assistant/chat",
        json={
            "message": "Find a home in Tunis",
            "history": [{"role": "user", "content": "Hello"}],
            "listings": [
                {
                    "id": 1,
                    "title": "Home in Tunis",
                    "address": "Tunis",
                    "description": "",
                    "room_categories": [],
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == {"reply": "Find a home in Tunis:1:1"}


def test_room_description_route_forwards_raw_image_and_language(monkeypatch):
    monkeypatch.setattr(
        routes,
        "generate_room_description",
        lambda image, language: {
            "room_category": "bedroom",
            "room_confidence": 0.8,
            "visual_caption": f"caption-{len(image)}",
            "description": f"description-{language}",
            "requires_review": True,
        },
    )
    response = TestClient(app).post(
        "/assistant/describe-room?language=ar",
        content=b"room-photo",
        headers={"content-type": "image/png"},
    )

    assert response.status_code == 200
    assert response.json()["description"] == "description-ar"
    assert response.json()["visual_caption"] == "caption-10"

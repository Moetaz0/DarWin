import sys
from io import BytesIO
from types import ModuleType

from PIL import Image

from darwin_ml.inference import assistant


def _image_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (64, 64), color=(150, 140, 130)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_chat_prompt_includes_listing_context_and_conversation(monkeypatch):
    captured = {}

    def generate(messages, max_new_tokens=192):
        captured["messages"] = messages
        return "A response"

    monkeypatch.setattr(assistant, "_generate_text", generate)

    answer = assistant.answer_darwin_question(
        "Show me the Tunis apartment",
        [{"role": "user", "content": "I want a home."}],
        [
            {
                "id": 7,
                "title": "Tunis apartment",
                "address": "Tunis",
                "description": "A current property listing.",
                "room_categories": ["bedroom"],
                "room_counts": {"bedroom": 2},
                "latitude": "36.806500",
                "longitude": "10.181500",
            }
        ],
    )

    assert answer == "A response"
    assert "Tunis apartment" in captured["messages"][0]["content"]
    assert "room_counts" in captured["messages"][0]["content"]
    assert "36.806500" in captured["messages"][0]["content"]
    assert "Never invent property" in captured["messages"][0]["content"]
    assert "Do not claim" in captured["messages"][0]["content"]
    assert "generic numbered property-information questionnaire" in captured["messages"][0]["content"]
    assert captured["messages"][1]["content"] == "I want a home."
    assert captured["messages"][2]["content"] == "Show me the Tunis apartment"


def test_generic_property_questionnaire_is_replaced_without_listing_context(monkeypatch):
    monkeypatch.setattr(
        assistant,
        "_generate_text",
        lambda _messages, max_new_tokens=192: (
            "1. Property Type\n2. Number of Bedrooms\n"
            "3. Number of Bathrooms\n4. Number of Floors\n"
            "5. Type of Roof\n6. Garage Size\n7. Parking"
        ),
    )

    answer = assistant.answer_darwin_question("Hello", [], [])

    assert answer == "Hello! How can I help you with DarWin or its property listings?"


def test_room_description_is_an_editable_multilingual_suggestion(monkeypatch):
    classifier = ModuleType("darwin_ml.inference.classifier")
    classifier.predict_image = lambda _image: {
        "predicted_category": "bedroom",
        "model_score": 0.8,
    }
    monkeypatch.setitem(sys.modules, classifier.__name__, classifier)
    monkeypatch.setattr(assistant, "_caption_room", lambda _image: "A bed by a window.")
    prompts = {}

    def generate(messages, max_new_tokens=192):
        prompts["messages"] = messages
        prompts["max_new_tokens"] = max_new_tokens
        return "Chambre avec un lit près d'une fenêtre."

    monkeypatch.setattr(assistant, "_generate_text", generate)

    result = assistant.generate_room_description(_image_bytes(), "fr")

    assert result["room_category"] == "bedroom"
    assert result["visual_caption"] == "A bed by a window."
    assert result["description"] == "Chambre avec un lit près d'une fenêtre."
    assert result["requires_review"] is True
    assert "French" in prompts["messages"][0]["content"]
    assert prompts["max_new_tokens"] == 120

from darwin_ml.api.main import app


def test_analyze_photo_openapi_exposes_binary_image_upload():
    operation = app.openapi()["paths"]["/analyze-photo"]["post"]
    request_body = operation["requestBody"]

    assert request_body["required"] is True
    assert set(request_body["content"]) == {
        "image/gif",
        "image/jpeg",
        "image/png",
        "image/webp",
    }
    assert all(
        media_type["schema"] == {"type": "string", "format": "binary"}
        for media_type in request_body["content"].values()
    )
    assert {
        parameter["name"]: parameter
        for parameter in operation["parameters"]
    }["include_grad_cam"]["in"] == "query"

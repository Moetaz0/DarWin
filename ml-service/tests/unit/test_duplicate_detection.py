from darwin_ml.inference.duplicate_detection import compare_fingerprints


def test_identical_hashes_are_exact_duplicates():
    fingerprint = {
        "sha256": "same",
        "embeddings": [[1.0, 0.0]],
    }

    result = compare_fingerprints(fingerprint, fingerprint)

    assert result["match_type"] == "exact_duplicate"
    assert result["similarity_score"] == 1.0
    assert result["review_recommended"] is True


def test_similar_crop_embedding_is_a_near_duplicate():
    uploaded = {
        "sha256": "uploaded",
        "embeddings": [[0.0, 1.0], [1.0, 0.0]],
    }
    existing = {
        "sha256": "existing",
        "embeddings": [[1.0, 0.0]],
    }

    result = compare_fingerprints(uploaded, existing)

    assert result["match_type"] == "near_duplicate"
    assert result["similarity_score"] == 1.0
    assert result["review_recommended"] is True


def test_dissimilar_embeddings_are_not_matches():
    result = compare_fingerprints(
        {"sha256": "uploaded", "embeddings": [[1.0, 0.0]]},
        {"sha256": "existing", "embeddings": [[0.0, 1.0]]},
    )

    assert result["match_type"] == "no_match"
    assert result["similarity_score"] == 0.0
    assert result["review_recommended"] is False

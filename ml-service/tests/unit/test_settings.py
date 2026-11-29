from darwin_ml.settings import DATASET_DIR, MODEL_DIR, PROJECT_ROOT, UPLOAD_DIR


def test_runtime_directories_are_under_project_root():
    assert DATASET_DIR.parent == PROJECT_ROOT
    assert MODEL_DIR.parent == PROJECT_ROOT
    assert UPLOAD_DIR.parent == PROJECT_ROOT

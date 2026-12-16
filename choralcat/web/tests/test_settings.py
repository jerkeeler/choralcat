from django.core.files.storage import default_storage


def test_uploads_go_to_object_storage() -> None:
    assert default_storage.__class__.__name__ in ("S3Boto3Storage", "S3Storage")

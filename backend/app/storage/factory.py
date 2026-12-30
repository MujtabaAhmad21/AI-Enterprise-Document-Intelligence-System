"""Builds the configured FileStorage adapter. Production is guaranteed `s3` by Settings'
ENV-036 assertion (T-1.2) — there is nothing further to guard here."""

from functools import lru_cache

from app.config import settings
from app.storage.base import FileStorage
from app.storage.local import LocalStorage
from app.storage.s3 import S3Storage


@lru_cache(maxsize=1)
def get_storage() -> FileStorage:
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_local_root)

    assert settings.storage_s3_endpoint is not None
    assert settings.storage_s3_bucket is not None
    assert settings.storage_s3_access_key is not None
    assert settings.storage_s3_secret_key is not None
    return S3Storage(
        endpoint_url=settings.storage_s3_endpoint,
        region_name=settings.storage_s3_region,
        bucket=settings.storage_s3_bucket,
        access_key=settings.storage_s3_access_key.get_secret_value(),
        secret_key=settings.storage_s3_secret_key.get_secret_value(),
    )

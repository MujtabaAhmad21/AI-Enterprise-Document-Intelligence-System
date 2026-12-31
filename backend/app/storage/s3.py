"""S3-compatible storage adapter (ADR-018). MinIO in Compose for development; S3/GCS-via-S3-API
in production."""

import io
from typing import BinaryIO

import boto3
from botocore.exceptions import ClientError

from app.storage.base import StorageError


class S3Storage:
    def __init__(
        self,
        *,
        endpoint_url: str | None,
        region_name: str,
        bucket: str,
        access_key: str,
        secret_key: str,
    ) -> None:
        self._bucket = bucket
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region_name,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )

    def put(self, key: str, stream: BinaryIO) -> None:
        try:
            self._client.upload_fileobj(stream, self._bucket, key)
        except (ClientError, OSError) as exc:
            raise StorageError(str(exc)) from exc

    def get(self, key: str) -> BinaryIO:
        buffer = io.BytesIO()
        try:
            self._client.download_fileobj(self._bucket, key, buffer)
        except (ClientError, OSError) as exc:
            raise StorageError(str(exc)) from exc
        buffer.seek(0)
        return buffer

    def delete(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except ClientError as exc:
            raise StorageError(str(exc)) from exc

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self._bucket, Key=key)
            return True
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                return False
            raise StorageError(str(exc)) from exc

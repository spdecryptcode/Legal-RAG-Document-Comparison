"""MinIO (S3-compatible) storage client."""

import io
from typing import BinaryIO

import aioboto3
import structlog

from app.config import settings

logger = structlog.get_logger(__name__)


class StorageClient:
    """Async MinIO/S3 client for file storage."""

    def __init__(self) -> None:
        self._session = aioboto3.Session()

    def _get_client_kwargs(self) -> dict:
        return {
            "service_name": "s3",
            "endpoint_url": f"{'https' if settings.minio_secure else 'http'}://{settings.minio_endpoint}",
            "aws_access_key_id": settings.minio_access_key,
            "aws_secret_access_key": settings.minio_secret_key,
            "region_name": "us-east-1",
        }

    async def ensure_buckets(self) -> None:
        """Create required buckets if they don't exist."""
        buckets = [
            settings.minio_bucket_uploads,
            settings.minio_bucket_processed,
            settings.minio_bucket_exports,
            settings.minio_bucket_backups,
        ]
        async with self._session.client(**self._get_client_kwargs()) as s3:
            for bucket in buckets:
                try:
                    await s3.head_bucket(Bucket=bucket)
                except Exception:
                    await s3.create_bucket(Bucket=bucket)
                    logger.info("bucket_created", bucket=bucket)

    async def upload_file(
        self,
        bucket: str,
        key: str,
        data: BinaryIO | bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Upload a file to storage. Returns the object key."""
        async with self._session.client(**self._get_client_kwargs()) as s3:
            if isinstance(data, bytes):
                data = io.BytesIO(data)
            await s3.upload_fileobj(
                data,
                bucket,
                key,
                ExtraArgs={"ContentType": content_type},
            )
            logger.info("file_uploaded", bucket=bucket, key=key)
            return key

    async def download_file(self, bucket: str, key: str) -> bytes:
        """Download a file from storage."""
        async with self._session.client(**self._get_client_kwargs()) as s3:
            response = await s3.get_object(Bucket=bucket, Key=key)
            data = await response["Body"].read()
            return data

    async def get_presigned_url(
        self, bucket: str, key: str, expires_in: int = 3600
    ) -> str:
        """Generate a pre-signed download URL."""
        async with self._session.client(**self._get_client_kwargs()) as s3:
            url = await s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": key},
                ExpiresIn=expires_in,
            )
            return url

    async def delete_file(self, bucket: str, key: str) -> None:
        """Delete a file from storage."""
        async with self._session.client(**self._get_client_kwargs()) as s3:
            await s3.delete_object(Bucket=bucket, Key=key)
            logger.info("file_deleted", bucket=bucket, key=key)

    async def file_exists(self, bucket: str, key: str) -> bool:
        """Check if a file exists in storage."""
        async with self._session.client(**self._get_client_kwargs()) as s3:
            try:
                await s3.head_object(Bucket=bucket, Key=key)
                return True
            except Exception:
                return False

    async def health_check(self) -> bool:
        """Check if MinIO is reachable."""
        try:
            async with self._session.client(**self._get_client_kwargs()) as s3:
                await s3.list_buckets()
            return True
        except Exception as e:
            logger.error("minio_health_check_failed", error=str(e))
            return False


# Singleton instance
storage_client = StorageClient()

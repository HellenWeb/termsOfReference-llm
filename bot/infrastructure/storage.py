import asyncio
import shutil
from pathlib import Path
from typing import Protocol

from bot.config import Settings


class ObjectStorage(Protocol):
    async def upload_file(
        self,
        file_path: Path,
        object_key: str,
        *,
        content_type: str,
    ) -> str: ...


class LocalObjectStorage:
    """Локальное хранилище для разработки, когда S3 не настроен."""

    def __init__(self, base_dir: str | Path) -> None:
        self._base_dir = Path(base_dir).resolve()

    async def upload_file(
        self,
        file_path: Path,
        object_key: str,
        *,
        content_type: str,
    ) -> str:
        _ = content_type
        return await asyncio.to_thread(self._copy_file, file_path, object_key)

    def _copy_file(self, file_path: Path, object_key: str) -> str:
        target = (self._base_dir / object_key.lstrip("/")).resolve()
        # Защита от path traversal через object_key
        if not target.is_relative_to(self._base_dir):
            raise ValueError(f"Некорректный ключ хранилища: {object_key}")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file_path, target)
        return str(target)


class S3ObjectStorage:
    """Клиент для S3-совместимых хранилищ (MinIO, R2, Yandex Object Storage, AWS)."""

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None,
        access_key: str | None,
        secret_key: str | None,
        region: str,
        public_url: str | None,
    ) -> None:
        import boto3

        self._bucket = bucket
        self._public_url = public_url.rstrip("/") if public_url else None
        self._endpoint_url = endpoint_url.rstrip("/") if endpoint_url else None
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    async def upload_file(
        self,
        file_path: Path,
        object_key: str,
        *,
        content_type: str,
    ) -> str:
        return await asyncio.to_thread(self._upload_sync, file_path, object_key, content_type)

    def _upload_sync(self, file_path: Path, object_key: str, content_type: str) -> str:
        self._client.upload_file(
            str(file_path),
            self._bucket,
            object_key,
            ExtraArgs={"ContentType": content_type},
        )
        if self._public_url:
            return f"{self._public_url}/{object_key}"
        if self._endpoint_url:
            return f"{self._endpoint_url}/{self._bucket}/{object_key}"
        return f"s3://{self._bucket}/{object_key}"


def create_storage(settings: Settings) -> ObjectStorage:
    if settings.s3_bucket:
        return S3ObjectStorage(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key.get_secret_value() if settings.s3_access_key else None,
            secret_key=settings.s3_secret_key.get_secret_value() if settings.s3_secret_key else None,
            region=settings.s3_region,
            public_url=settings.s3_public_url,
        )
    return LocalObjectStorage(settings.local_storage_dir)

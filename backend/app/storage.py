import hashlib
import os
import tempfile
import uuid
from pathlib import Path, PurePosixPath
from typing import Protocol

from fastapi import Request

from app.config import Settings


def version_key(tenant_id: uuid.UUID, document_id: uuid.UUID, seq: int, kind: str) -> str:
    """Unique per attempt: an orphan blob from a rolled-back transaction never blocks a retry of the same seq."""
    return f"{tenant_id}/{document_id}/{seq:03d}-{kind}-{uuid.uuid4().hex[:8]}.pdf"


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> str: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


def check_key(key: str) -> str:
    """Trust boundary: a key is relative, '/'-separated, without '..' or empty segments."""
    parts = key.split("/")
    if "\\" in key or ":" in key or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"Clé de stockage invalide : {key!r}")
    return key


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / PurePosixPath(check_key(key))

    def put(self, key: str, data: bytes, content_type: str) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.link(tmp, path)  # atomic, raises FileExistsError; a failed write never leaves a partial key
        finally:
            os.unlink(tmp)
        return hashlib.sha256(data).hexdigest()

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class S3Storage:
    def __init__(self, endpoint_url: str, bucket: str, access_key_id: str, secret_access_key: str):
        import boto3
        from botocore.config import Config

        self.bucket = bucket
        # R2: region "auto", and none of the checksums boto3 adds by default
        self.client = boto3.client("s3", endpoint_url=endpoint_url, aws_access_key_id=access_key_id,
                                   aws_secret_access_key=secret_access_key, region_name="auto",
                                   config=Config(request_checksum_calculation="when_required",
                                                 response_checksum_validation="when_required"))

    def put(self, key: str, data: bytes, content_type: str) -> str:
        from botocore.exceptions import ClientError

        try:  # IfNoneMatch: a kept file is never overwritten. R2 encrypts everything by itself and refuses the SSE header.
            self.client.put_object(Bucket=self.bucket, Key=check_key(key), Body=data, ContentType=content_type, IfNoneMatch="*")
        except ClientError as e:
            if e.response["Error"]["Code"] == "PreconditionFailed":
                raise FileExistsError(key)
            raise
        return hashlib.sha256(data).hexdigest()

    def get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=check_key(key))["Body"].read()

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=check_key(key))
            return True
        except ClientError as e:
            if e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=check_key(key))  # S3 treats a missing key as success


def get_storage(request: Request) -> Storage:
    return make_storage(request.app.state.settings)


def make_storage(s: Settings) -> Storage:
    if s.storage_backend == "s3":
        return S3Storage(s.s3_endpoint, s.s3_bucket, s.s3_key, s.s3_secret)
    return LocalStorage(s.storage_dir)

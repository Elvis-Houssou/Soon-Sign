import base64
import hashlib
import hmac
import json
import os
import tempfile
import uuid
from datetime import timedelta
from pathlib import Path, PurePosixPath
from typing import Protocol
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response

from app import clock
from app.config import Settings


def version_key(tenant_id: uuid.UUID, document_id: uuid.UUID, seq: int, kind: str) -> str:
    """Unique per attempt: an orphan blob from a rolled-back transaction never blocks a retry of the same seq."""
    return f"{tenant_id}/{document_id}/{seq:03d}-{kind}-{uuid.uuid4().hex[:8]}.pdf"


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> str: ...
    def get(self, key: str) -> bytes: ...
    def url(self, key: str, filename: str, ttl_s: int = 300) -> str: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


def check_key(key: str) -> str:
    """Trust boundary: a key is relative, '/'-separated, without '..' or empty segments."""
    parts = key.split("/")
    if "\\" in key or ":" in key or any(p in ("", ".", "..") for p in parts):
        raise ValueError(f"Clé de stockage invalide : {key!r}")
    return key


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _sign(secret: str, payload: str) -> str:
    return _b64(hmac.new(secret.encode(), payload.encode(), hashlib.sha256).digest())


class LocalStorage:
    def __init__(self, root: Path, secret: str):
        self.root, self.secret = Path(root), secret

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

    def url(self, key: str, filename: str, ttl_s: int = 300) -> str:
        exp = int((clock.now() + timedelta(seconds=ttl_s)).timestamp())
        payload = _b64(json.dumps({"k": check_key(key), "f": filename, "e": exp}).encode())
        return f"/api/files/{payload}.{_sign(self.secret, payload)}"


class S3Storage:
    def __init__(self, endpoint_url: str, bucket: str, access_key_id: str, secret_access_key: str):
        import boto3

        self.bucket = bucket
        self.client = boto3.client("s3", endpoint_url=endpoint_url, aws_access_key_id=access_key_id,
                                   aws_secret_access_key=secret_access_key)

    def put(self, key: str, data: bytes, content_type: str) -> str:
        check_key(key)
        # shortcut: race between head and put; use put_object(IfNoneMatch="*") once the target (R2) supports it
        if self.exists(key):
            raise FileExistsError(key)
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType=content_type,
                               ServerSideEncryption="AES256")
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

    def url(self, key: str, filename: str, ttl_s: int = 300) -> str:
        return self.client.generate_presigned_url(
            "get_object", ExpiresIn=ttl_s,
            Params={"Bucket": self.bucket, "Key": check_key(key),
                    "ResponseContentDisposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}"})


def get_storage(request: Request) -> Storage:
    return make_storage(request.app.state.settings)


def make_storage(s: Settings) -> Storage:
    if s.storage_backend == "s3":
        return S3Storage(s.s3_endpoint, s.s3_bucket, s.s3_key, s.s3_secret)
    return LocalStorage(s.storage_dir, s.jwt_secret)


router = APIRouter()


@router.get("/api/files/{signed}")
async def download(signed: str, request: Request, storage: Storage = Depends(get_storage)) -> Response:
    invalid = HTTPException(403, "Lien de téléchargement invalide")
    payload, _, sig = signed.partition(".")
    if not isinstance(storage, LocalStorage) or not hmac.compare_digest(sig.encode(), _sign(storage.secret, payload).encode()):
        raise invalid
    try:
        claims = json.loads(_unb64(payload))
        key, filename, exp = claims["k"], claims["f"], claims["e"]
    except (ValueError, KeyError, TypeError, AttributeError):
        raise invalid
    if exp <= clock.now().timestamp():
        raise HTTPException(410, "Lien de téléchargement expiré")
    try:
        data = storage.get(key)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404, "Fichier introuvable")
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}"})

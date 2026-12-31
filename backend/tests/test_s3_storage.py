import pytest
from botocore.stub import Stubber

from app.storage import S3Storage


@pytest.fixture
def s3():
    storage = S3Storage("https://compte.eu.r2.cloudflarestorage.com", "documents", "cle", "secret")
    with Stubber(storage.client) as stub:
        yield storage, stub


def test_put_never_overwrites_and_sends_no_sse_header(s3):
    storage, stub = s3
    # exact parameters: R2 does not support ServerSideEncryption
    stub.add_response("put_object", {}, {"Bucket": "documents", "Key": "a/b.pdf", "Body": b"x", "ContentType": "application/pdf",
                                         "IfNoneMatch": "*"})
    storage.put("a/b.pdf", b"x", "application/pdf")
    stub.add_client_error("put_object", "PreconditionFailed", http_status_code=412, expected_params=None)
    with pytest.raises(FileExistsError):
        storage.put("a/b.pdf", b"y", "application/pdf")

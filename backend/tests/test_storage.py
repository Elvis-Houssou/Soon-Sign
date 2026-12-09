import hashlib
from datetime import timedelta

import pytest

from app.storage import LocalStorage, get_storage

SECRET = "x" * 32


def test_put_returns_sha256_and_roundtrips(tmp_path):
    s = LocalStorage(tmp_path, SECRET)
    assert s.put("t/d/001-original.pdf", b"%PDF-1.7", "application/pdf") == hashlib.sha256(b"%PDF-1.7").hexdigest()
    assert s.get("t/d/001-original.pdf") == b"%PDF-1.7"
    assert s.exists("t/d/001-original.pdf") and not s.exists("t/d/002-original.pdf")


def test_put_never_overwrites(tmp_path):
    s = LocalStorage(tmp_path, SECRET)
    s.put("k", b"a", "x")
    with pytest.raises(FileExistsError):
        s.put("k", b"b", "x")
    assert s.get("k") == b"a"


@pytest.mark.parametrize("key", ["/abs", "../x", "a/../../x", "a\\b", "a//b", "", "a/", "C:/x"])
def test_unsafe_keys_rejected(tmp_path, key):
    s = LocalStorage(tmp_path, SECRET)
    for call in (lambda: s.put(key, b"a", "x"), lambda: s.get(key), lambda: s.exists(key)):
        with pytest.raises(ValueError):
            call()


async def test_signed_url_downloads(tmp_path, app, client):
    s = LocalStorage(tmp_path, app.state.settings.jwt_secret)
    app.dependency_overrides[get_storage] = lambda: s
    s.put("t/d/001-original.pdf", b"%PDF-1.7", "application/pdf")
    r = await client.get(s.url("t/d/001-original.pdf", "contrat.pdf"))
    assert r.status_code == 200 and r.content == b"%PDF-1.7"
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("attachment") and "contrat.pdf" in r.headers["content-disposition"]


async def test_bad_signature_403_and_expired_410(tmp_path, app, client, frozen_time):
    s = LocalStorage(tmp_path, app.state.settings.jwt_secret)
    app.dependency_overrides[get_storage] = lambda: s
    s.put("k.pdf", b"a", "application/pdf")
    url = s.url("k.pdf", "a.pdf", ttl_s=300)
    r = await client.get(url[:-2] + ("AA" if not url.endswith("AA") else "BB"))
    assert r.status_code == 403 and "invalide" in r.json()["detail"]
    assert (await client.get("/api/files/n-importe-quoi")).status_code == 403
    other = LocalStorage(tmp_path, "y" * 32)
    assert (await client.get(other.url("k.pdf", "a.pdf"))).status_code == 403
    frozen_time.tick(seconds=299)
    assert (await client.get(url)).status_code == 200
    frozen_time.tick(seconds=2)
    r = await client.get(url)
    assert r.status_code == 410 and "expiré" in r.json()["detail"]


async def test_non_ascii_token_is_403(app, client):
    assert (await client.get("/api/files/%C3%A9.x")).status_code == 403


def test_failed_write_leaves_key_free(tmp_path, monkeypatch):
    s = LocalStorage(tmp_path, SECRET)
    monkeypatch.setattr("app.storage.os.link", lambda *a: (_ for _ in ()).throw(OSError("disque plein")))
    with pytest.raises(OSError):
        s.put("t/k.pdf", b"a", "x")
    monkeypatch.undo()
    assert not s.exists("t/k.pdf") and list((tmp_path / "t").iterdir()) == []
    s.put("t/k.pdf", b"a", "x")

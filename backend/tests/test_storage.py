import hashlib

import pytest

from app.storage import LocalStorage


def test_put_returns_sha256_and_roundtrips(tmp_path):
    s = LocalStorage(tmp_path)
    assert s.put("t/d/001-original.pdf", b"%PDF-1.7", "application/pdf") == hashlib.sha256(b"%PDF-1.7").hexdigest()
    assert s.get("t/d/001-original.pdf") == b"%PDF-1.7"
    assert s.exists("t/d/001-original.pdf") and not s.exists("t/d/002-original.pdf")


def test_put_never_overwrites(tmp_path):
    s = LocalStorage(tmp_path)
    s.put("k", b"a", "x")
    with pytest.raises(FileExistsError):
        s.put("k", b"b", "x")
    assert s.get("k") == b"a"


@pytest.mark.parametrize("key", ["/abs", "../x", "a/../../x", "a\\b", "a//b", "", "a/", "C:/x"])
def test_unsafe_keys_rejected(tmp_path, key):
    s = LocalStorage(tmp_path)
    for call in (lambda: s.put(key, b"a", "x"), lambda: s.get(key), lambda: s.exists(key)):
        with pytest.raises(ValueError):
            call()


def test_failed_write_leaves_key_free(tmp_path, monkeypatch):
    s = LocalStorage(tmp_path)
    monkeypatch.setattr("app.storage.os.link", lambda *a: (_ for _ in ()).throw(OSError("disque plein")))
    with pytest.raises(OSError):
        s.put("t/k.pdf", b"a", "x")
    monkeypatch.undo()
    assert not s.exists("t/k.pdf") and list((tmp_path / "t").iterdir()) == []
    s.put("t/k.pdf", b"a", "x")

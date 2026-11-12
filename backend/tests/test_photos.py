import pytest

from app.photos import LocalStorage, PhotoError, sniff


def test_sniff_recognizes_formats():
    assert sniff(b"\xff\xd8\xff\xe0rest") == ("image/jpeg", "jpg")
    assert sniff(b"\x89PNG\r\n\x1a\nrest") == ("image/png", "png")
    assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == ("image/webp", "webp")


def test_sniff_rejects_non_images():
    with pytest.raises(PhotoError):
        sniff(b"<html><script>alert(1)</script>")


def test_local_storage_roundtrip(tmp_path):
    st = LocalStorage(str(tmp_path))
    st.put("7/abc.jpg", b"data")
    assert st.path("7/abc.jpg").read_bytes() == b"data"

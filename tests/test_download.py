from unittest.mock import patch

import httpx
import pytest

from moodle_mcp import _safe_name, descargar


@pytest.fixture(autouse=True)
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("MOODLE_URL", "https://moodle.example")
    monkeypatch.setenv("MOODLE_TOKEN", "fake-token")
    monkeypatch.setenv("MOODLE_DOWNLOAD_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))


@pytest.mark.parametrize("name", ["CON", "NUL.txt", "com1"])
def test_safe_name_rejects_windows_reserved_names(name):
    with pytest.raises(ValueError, match="Nombre de archivo o subcarpeta no válido"):
        _safe_name(name)


def test_safe_name_accepts_regular_filename():
    assert _safe_name("apuntes.pdf") == "apuntes.pdf"


@pytest.mark.parametrize("url", [
    "https://other.example/file.pdf",
    "https://moodle.example@other.example/file.pdf",
    "http://moodle.example/file.pdf",
    "https://moodle.example:8443/file.pdf",
])
def test_rejects_other_origin_before_request(url):
    with patch("moodle_mcp.httpx.request") as request:
        with pytest.raises(ValueError, match="mismo origen"):
            descargar(url)
        request.assert_not_called()


def test_sanitizes_download_path_and_preserves_query(tmp_path):
    response = httpx.Response(200, content=b"file")
    with patch("moodle_mcp.httpx.request", return_value=response) as request:
        path = descargar(
            "https://moodle.example/file/..%2F..%5Cnotas.pdf?forcedownload=1&token=old",
            "../curso",
        )
    expected = tmp_path / "_curso" / "_.._notas.pdf"
    assert path == str(expected)
    assert expected.read_bytes() == b"file"
    assert dict(request.call_args.args[1].params) == {"forcedownload": "1", "token": "fake-token"}
    assert request.call_args.kwargs["follow_redirects"] is False


@pytest.mark.parametrize("subcarpeta", [None, "Estadística"])
def test_download_to_user_folder(tmp_path, subcarpeta):
    folder = tmp_path / "home" / "OneDrive" / "Desktop" / "Cursos"
    carpeta = "~/OneDrive/Desktop/Cursos" if subcarpeta else str(folder)
    with patch("moodle_mcp.httpx.request", return_value=httpx.Response(200, content=b"file")):
        path = descargar("https://moodle.example/notas.pdf", subcarpeta, carpeta=carpeta)
    expected = folder / (subcarpeta or "") / "notas.pdf"
    assert path == str(expected)
    assert expected.read_bytes() == b"file"


@pytest.mark.parametrize("carpeta, subcarpeta", [
    ("~/../fuera", None),
    ("~/Documentos/aPpDaTa/Cursos", None),
    ("~/Documentos/.oculta/Cursos", None),
    ("~", "AppData"),
])
def test_rejects_unsafe_download_folder(carpeta, subcarpeta):
    with patch("moodle_mcp.httpx.request") as request:
        with pytest.raises(ValueError, match="dentro de tu carpeta de usuario"):
            descargar("https://moodle.example/notas.pdf", subcarpeta, carpeta=carpeta)
        request.assert_not_called()


def test_rejects_relative_download_folder():
    with patch("moodle_mcp.httpx.request") as request:
        with pytest.raises(ValueError, match="ruta absoluta"):
            descargar("https://moodle.example/notas.pdf", carpeta="Cursos")
        request.assert_not_called()


@pytest.mark.parametrize("content", [b"original", b"nuevo"])
def test_reuses_only_identical_download(tmp_path, content):
    url = "https://moodle.example/notas.pdf"
    original = tmp_path / "notas.pdf"
    responses = [httpx.Response(200, content=data) for data in (b"original", content)]
    with patch("moodle_mcp.httpx.request", side_effect=responses) as request:
        assert descargar(url) == str(original)
        result = descargar(url)
    assert request.call_count == 2
    assert original.read_bytes() == b"original"
    if content == b"original":
        assert result == f"{original} (ya estaba descargado)"
        assert list(tmp_path.iterdir()) == [original]
    else:
        copy = tmp_path / "notas (2).pdf"
        assert result == str(copy)
        assert copy.read_bytes() == content
        assert set(tmp_path.iterdir()) == {original, copy}

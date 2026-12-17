from unittest.mock import patch
from urllib.parse import quote, quote_plus

import httpx
import pytest

from moodle_mcp import _call, _json, _request


@pytest.mark.parametrize(("error", "message"), [
    (httpx.ConnectError, "No se pudo conectar con moodle.example. Revisa MOODLE_URL."),
    (httpx.ConnectTimeout, "Se agotó el tiempo de espera"),
    (httpx.ReadTimeout, "Se agotó el tiempo de espera"),
    (httpx.InvalidURL, "MOODLE_URL no es válida"),
    (httpx.UnsupportedProtocol, "MOODLE_URL no es válida"),
    (httpx.ReadError, "Falló la comunicación con Moodle"),
])
def test_request_diagnoses_transport_errors(error, message):
    url = "https://moodle.example/archivo"
    with patch("moodle_mcp.httpx.request", side_effect=error("detalle interno")):
        with pytest.raises(ValueError) as exc:
            _request("GET", url)
    assert message in str(exc.value)
    assert "detalle interno" not in str(exc.value)
    assert exc.value.__suppress_context__


def test_request_rejects_relative_url():
    with patch("moodle_mcp.httpx.request") as request:
        with pytest.raises(ValueError, match="no es válida"):
            _request("GET", "/archivo")
    request.assert_not_called()


@pytest.mark.parametrize(("code", "detail", "hint"), [
    ("invalidtoken", "", "moodle-mcp-token"),
    ("tokenexpired", "", "moodle-mcp-token"),
    ("accessexception", "Invalid token - token expired", "moodle-mcp-token"),
    ("accessexception", "Invalid session based token - session not found or expired", "moodle-mcp-token"),
    ("enablewsdescription", "", "debe habilitar el acceso desde la app móvil"),
    ("servicenotavailable", "", "debe habilitar el acceso desde la app móvil"),
    ("accessexception", "Web service is not available", "debe habilitar el acceso desde la app móvil"),
    ("accessexception", "Missing capability", ""),
])
def test_moodle_error_code_and_hint(code, detail, hint):
    response = httpx.Response(200, json={"errorcode": code, "message": "Error de prueba", "debuginfo": detail})
    with pytest.raises(ValueError) as exc:
        _json(response)
    prefix = f"Moodle ({code}): Error de prueba"
    assert str(exc.value).startswith(prefix)
    if hint:
        assert hint in str(exc.value)
    else:
        assert str(exc.value) == prefix
    if hint == "moodle-mcp-token":
        assert str(exc.value).endswith(
            "Genera uno nuevo con: uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-token"
        )
    if detail:
        assert detail not in str(exc.value)


def test_redacts_secrets_in_message_and_errorcode():
    sample = "marcador +/"
    message = " ".join((sample, quote(sample, safe=""), quote_plus(sample)))
    response = httpx.Response(200, json={"errorcode": sample, "message": message})
    with pytest.raises(ValueError) as exc:
        _json(response, sample)
    assert str(exc.value) == "Moodle ([oculto]): [oculto] [oculto] [oculto]"


@pytest.mark.parametrize(("status", "body", "hint"), [
    (404, b"<html></html>", "URL base de Moodle"),
    (403, b"", "app móvil"),
    (500, b"", "HTTP 500"),
])
def test_rest_http_error(monkeypatch, status, body, hint):
    monkeypatch.setenv("MOODLE_URL", "https://moodle.example/aula")
    monkeypatch.setenv("MOODLE_TOKEN", "marcador de prueba")
    with patch("moodle_mcp.httpx.request", return_value=httpx.Response(status, content=body)):
        with pytest.raises(ValueError, match=hint):
            _call("core_webservice_get_site_info")

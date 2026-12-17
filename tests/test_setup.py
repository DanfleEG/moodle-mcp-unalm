from unittest.mock import Mock, call

import httpx
import pytest

import moodle_mcp


SITE_URL = "https://moodle.example"
FAKE_TOKEN = "token-de-prueba"
SITE_INFO = {"sitename": "Aula de prueba", "username": "usuario-de-prueba"}
SERVER_COMMAND = [
    "uvx", "--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp",
]


@pytest.fixture
def setup_mocks(monkeypatch):
    mocks = Mock()
    mocks.password.return_value = FAKE_TOKEN
    mocks.browser.return_value = FAKE_TOKEN
    mocks.request.return_value = httpx.Response(200, json=SITE_INFO)
    mocks.which.side_effect = lambda client: f"/ruta/{client}"
    mocks.save.return_value = True
    monkeypatch.setattr("sys.argv", ["moodle-mcp-setup"])
    monkeypatch.setattr("builtins.input", lambda: f" {SITE_URL}/ ")
    monkeypatch.setattr(moodle_mcp, "_password_token", mocks.password)
    monkeypatch.setattr(moodle_mcp, "_browser_token", mocks.browser)
    monkeypatch.setattr(moodle_mcp, "_request", mocks.request)
    monkeypatch.setattr(moodle_mcp.shutil, "which", mocks.which)
    monkeypatch.setattr(moodle_mcp, "_save_token", mocks.save)
    return mocks


@pytest.mark.parametrize("found, results", [
    (("claude", "codex"), (True, True)),
    (("claude", "codex"), (True, False)),
    (("codex",), (True,)),
    (("claude", "codex"), (False, False)),
    ((), ()),
])
def test_setup_detects_clients_and_only_prints_token_if_none_save(setup_mocks, capsys, found, results):
    setup_mocks.which.side_effect = lambda client: f"/ruta/{client}" if client in found else None
    setup_mocks.save.side_effect = results

    moodle_mcp.setup_main()

    assert setup_mocks.mock_calls == [
        call.password(SITE_URL),
        call.request(
            "POST", f"{SITE_URL}/webservice/rest/server.php",
            data={
                "wstoken": FAKE_TOKEN,
                "wsfunction": "core_webservice_get_site_info",
                "moodlewsrestformat": "json",
            },
        ),
        call.which("claude"),
        call.which("codex"),
        *(call.save(client, SITE_URL, FAKE_TOKEN, SERVER_COMMAND) for client in found),
    ]
    out, err = capsys.readouterr()
    assert "Conectado a Aula de prueba como usuario-de-prueba" in out
    assert (FAKE_TOKEN in out) == (not any(results))
    assert FAKE_TOKEN not in err
    assert ("No compartas este token" in err) == (not any(results))
    assert "Reinicia el cliente o usa /mcp para reconectar." in err


@pytest.mark.parametrize("selection, clients", [
    ("claude", ("claude",)),
    ("codex", ("codex",)),
    ("ambos", ("claude", "codex")),
])
def test_setup_browser_and_explicit_clients(setup_mocks, monkeypatch, selection, clients):
    executable = "/ruta con espacios/moodle-mcp"
    monkeypatch.setattr(
        "sys.argv", ["moodle-mcp-setup", "--navegador", "--cliente", selection, "--local-cmd", executable],
    )

    moodle_mcp.setup_main()

    setup_mocks.browser.assert_called_once_with(SITE_URL, SITE_URL)
    setup_mocks.password.assert_not_called()
    setup_mocks.which.assert_not_called()
    assert setup_mocks.save.call_args_list == [
        call(client, SITE_URL, FAKE_TOKEN, [executable]) for client in clients
    ]


@pytest.mark.parametrize("body, message", [
    ({"exception": "invalidtoken", "message": f"Token inválido: {FAKE_TOKEN}"}, "Token inválido"),
    ({"sitename": "Aula de prueba"}, "Moodle no devolvió el nombre del sitio y el usuario"),
])
def test_setup_rejects_unverified_token(setup_mocks, capsys, body, message):
    setup_mocks.request.return_value = httpx.Response(200, json=body)

    with pytest.raises(SystemExit, match=message) as error:
        moodle_mcp.setup_main()

    setup_mocks.which.assert_not_called()
    setup_mocks.save.assert_not_called()
    out, err = capsys.readouterr()
    assert not out
    assert FAKE_TOKEN not in err + str(error.value)

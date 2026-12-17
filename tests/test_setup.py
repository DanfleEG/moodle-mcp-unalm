import json
import os
import stat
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
def desktop_dir(monkeypatch, tmp_path):
    directory = tmp_path / "Claude"
    monkeypatch.setattr(moodle_mcp, "_desktop_config_dir", lambda: directory)
    return directory


@pytest.fixture
def setup_mocks(monkeypatch, desktop_dir):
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
def test_setup_browser_and_explicit_clients(setup_mocks, desktop_dir, monkeypatch, selection, clients):
    desktop_dir.mkdir()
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
    assert not list(desktop_dir.iterdir())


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


@pytest.mark.parametrize("entry", [moodle_mcp.setup_main, moodle_mcp.token_main])
def test_empty_url_uses_unalm_default(setup_mocks, monkeypatch, capsys, entry):
    monkeypatch.setattr("sys.argv", [entry.__name__])
    monkeypatch.setattr("builtins.input", lambda: "")

    entry()

    setup_mocks.password.assert_called_once_with(moodle_mcp.DEFAULT_URL)
    assert capsys.readouterr().err.startswith(
        f"URL de Moodle (Enter = UNALM, {moodle_mcp.DEFAULT_URL}): "
    )


@pytest.mark.parametrize("platform, subdirectory", [
    ("linux", ".config/Claude"),
    ("darwin", "Library/Application Support/Claude"),
    ("win32", "AppData/Claude"),
])
def test_desktop_config_path(monkeypatch, tmp_path, platform, subdirectory):
    monkeypatch.setattr(moodle_mcp.sys, "platform", platform)
    monkeypatch.setattr(moodle_mcp.Path, "home", lambda: tmp_path)
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppData"))

    assert moodle_mcp._desktop_config_dir() == tmp_path / subdirectory


def test_setup_detects_desktop_and_creates_private_config(setup_mocks, desktop_dir, tmp_path, capsys):
    desktop_dir.mkdir()
    uvx = tmp_path / "bin" / "uvx"
    setup_mocks.which.side_effect = lambda command: str(uvx) if command == "uvx" else None

    moodle_mcp.setup_main()

    setup_mocks.save.assert_not_called()
    config = desktop_dir / "claude_desktop_config.json"
    assert json.loads(config.read_text(encoding="utf-8")) == {
        "mcpServers": {"moodle-unalm": {
            "command": str(uvx), "args": SERVER_COMMAND[1:],
            "env": {"MOODLE_URL": SITE_URL, "MOODLE_TOKEN": FAKE_TOKEN},
        }},
    }
    if os.name == "posix":
        assert stat.S_IMODE(config.stat().st_mode) == 0o600
    out, err = capsys.readouterr()
    assert FAKE_TOKEN not in out + err
    assert "Cierra Claude Desktop por completo y vuelve a abrirlo." in err


@pytest.mark.parametrize("selection, cli_clients", [("desktop", ()), ("todos", ("claude", "codex"))])
def test_setup_updates_only_moodle_with_local_executable(
    setup_mocks, desktop_dir, tmp_path, monkeypatch, selection, cli_clients,
):
    desktop_dir.mkdir()
    config = desktop_dir / "claude_desktop_config.json"
    other_server = {"command": "otro-servidor"}
    config.write_text(json.dumps({
        "preferences": {"theme": "dark"},
        "mcpServers": {"otro": other_server, "moodle-unalm": {"command": "anterior"}},
    }), encoding="utf-8")
    executable = tmp_path / "bin local" / "moodle-mcp"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.argv", [
        "moodle-mcp-setup", "--cliente", selection, "--local-cmd", str(executable.relative_to(tmp_path)),
    ])

    moodle_mcp.setup_main()

    setup_mocks.which.assert_not_called()
    assert [entry.args[0] for entry in setup_mocks.save.call_args_list] == list(cli_clients)
    assert json.loads(config.read_text(encoding="utf-8")) == {
        "preferences": {"theme": "dark"},
        "mcpServers": {"otro": other_server, "moodle-unalm": {
            "command": str(executable), "args": [],
            "env": {"MOODLE_URL": SITE_URL, "MOODLE_TOKEN": FAKE_TOKEN},
        }},
    }


@pytest.mark.parametrize("contents", [b'{"incompleto":', b'{"mcpServers": []}', b'{"mcpServers": {"moodle": NaN}}'])
def test_setup_leaves_invalid_desktop_config_untouched(setup_mocks, desktop_dir, monkeypatch, capsys, contents):
    desktop_dir.mkdir()
    config = desktop_dir / "claude_desktop_config.json"
    config.write_bytes(contents)
    monkeypatch.setattr("sys.argv", ["moodle-mcp-setup", "--cliente", "desktop"])

    moodle_mcp.setup_main()

    assert config.read_bytes() == contents
    assert list(desktop_dir.iterdir()) == [config]
    out, err = capsys.readouterr()
    assert "claude_desktop_config.json no es un JSON de configuración válido" in err
    assert "No compartas este token" in err
    assert FAKE_TOKEN in out


@pytest.mark.parametrize("directory_exists", [True, False])
def test_setup_desktop_requires_config_dir_and_uvx(setup_mocks, desktop_dir, monkeypatch, capsys, directory_exists):
    if directory_exists:
        desktop_dir.mkdir()
    setup_mocks.which.side_effect = lambda command: None
    monkeypatch.setattr("sys.argv", ["moodle-mcp-setup", "--cliente", "desktop"])

    moodle_mcp.setup_main()

    assert not (desktop_dir / "claude_desktop_config.json").exists()
    out, err = capsys.readouterr()
    assert ("No se encontró uvx" if directory_exists else "No se encontró el directorio") in err
    assert FAKE_TOKEN in out

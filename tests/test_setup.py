import json
import os
import stat
from subprocess import DEVNULL, CalledProcessError
from unittest.mock import Mock, call

import httpx
import pytest

import moodle_mcp


SITE_URL = "https://moodle.example"
FAKE_TOKEN = "token-de-prueba"
SITE_INFO = {"sitename": "Aula de prueba", "username": "usuario-de-prueba"}
SERVER_COMMAND = [
    "uvx", "--python", "3.14", "--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp",
]
INSTALL_COMMAND = ["uv", "tool", "install", "--python", "3.14", "--force", SERVER_COMMAND[4]]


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
    monkeypatch.setattr("builtins.input", Mock(side_effect=[f" {SITE_URL}/ ", ""]))
    monkeypatch.setattr(moodle_mcp, "_password_token", mocks.password)
    monkeypatch.setattr(moodle_mcp, "_browser_token", mocks.browser)
    monkeypatch.setattr(moodle_mcp, "_request", mocks.request)
    monkeypatch.setattr(moodle_mcp.shutil, "which", mocks.which)
    monkeypatch.setattr(moodle_mcp, "_save_token", mocks.save)
    mocks.install = Mock(name="uv install", side_effect=CalledProcessError(1, INSTALL_COMMAND))
    mocks.bin_dir = Mock(name="uv bin dir")
    monkeypatch.setattr(moodle_mcp.subprocess, "run", mocks.install)
    monkeypatch.setattr(moodle_mcp.subprocess, "check_output", mocks.bin_dir)
    return mocks


@pytest.mark.parametrize("found, results", [
    (("claude", "codex"), (True, True)),
    (("claude", "codex"), (True, False)),
    (("codex",), (True,)),
    (("claude", "codex"), (False, False)),
    ((), ()),
])
def test_setup_detects_clients_and_shows_guide_if_none_save(setup_mocks, capsys, found, results):
    setup_mocks.which.side_effect = lambda client: f"/ruta/{client}" if client in found else None
    setup_mocks.save.side_effect = results

    moodle_mcp.setup_main()

    setup_mocks.install.assert_called_once_with(INSTALL_COMMAND, check=True, stdout=DEVNULL)
    setup_mocks.bin_dir.assert_not_called()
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
        *([] if any(results) else [call.which("uvx")]),
    ]
    out, err = capsys.readouterr()
    assert "Instalando moodle-mcp con Python 3.14 (puede tardar un minuto)..." in err
    assert (
        "No se pudo instalar o localizar moodle-mcp. Se usará uvx. "
        "Si estabas actualizando, cierra Claude Code, Codex y Claude Desktop y vuelve a ejecutar este comando."
    ) in err
    assert "Conectado a Aula de prueba como usuario-de-prueba" in err
    if any(results):
        assert not out
    else:
        entry = json.loads(out)["mcpServers"][moodle_mcp.SERVER_NAME]
        assert entry["env"]["MOODLE_TOKEN"] == FAKE_TOKEN
    assert FAKE_TOKEN not in err
    assert ("No compartas este token" in err) == (not any(results))
    assert ("¿También usas Claude Desktop? (s/N): " in err) == any(results)


@pytest.mark.parametrize("platform, name", [("linux", "moodle-mcp"), ("win32", "moodle-mcp.exe")])
def test_setup_registers_installed_server(setup_mocks, desktop_dir, tmp_path, monkeypatch, platform, name):
    desktop_dir.mkdir()
    executable = tmp_path / name
    executable.touch()
    setup_mocks.install.side_effect = None
    setup_mocks.bin_dir.return_value = f"{tmp_path}\n"
    monkeypatch.setattr(moodle_mcp.sys, "platform", platform)
    monkeypatch.setattr("sys.argv", ["moodle-mcp-setup", "--cliente", "todos"])

    moodle_mcp.setup_main()

    assert setup_mocks.install.call_args.args == (INSTALL_COMMAND,)
    assert setup_mocks.bin_dir.call_args.args == (["uv", "tool", "dir", "--bin"],)
    assert setup_mocks.save.call_args_list == [
        call(client, SITE_URL, FAKE_TOKEN, [str(executable)]) for client in ("claude", "codex")
    ]
    config = json.loads((desktop_dir / "claude_desktop_config.json").read_text(encoding="utf-8"))
    assert config["mcpServers"][moodle_mcp.SERVER_NAME]["command"] == str(executable)
    assert config["mcpServers"][moodle_mcp.SERVER_NAME]["args"] == []


def test_setup_uses_uvx_if_installed_server_is_missing(setup_mocks, tmp_path, monkeypatch, capsys):
    setup_mocks.install.side_effect = None
    setup_mocks.bin_dir.return_value = f"{tmp_path}\n"
    monkeypatch.setattr("sys.argv", ["moodle-mcp-setup", "--cliente", "codex"])

    moodle_mcp.setup_main()

    setup_mocks.save.assert_called_once_with("codex", SITE_URL, FAKE_TOKEN, SERVER_COMMAND)
    assert "No se pudo instalar o localizar moodle-mcp. Se usará uvx." in capsys.readouterr().err


@pytest.mark.parametrize("answer, shows_guide", [("s", True), ("sí", True), ("", False), ("n", False)])
def test_setup_asks_about_desktop_after_cli_success(setup_mocks, monkeypatch, capsys, answer, shows_guide):
    read_input = Mock(side_effect=[SITE_URL, answer])
    monkeypatch.setattr("builtins.input", read_input)

    moodle_mcp.setup_main()

    out, err = capsys.readouterr()
    assert read_input.call_count == 2
    assert "¿También usas Claude Desktop? (s/N): " in err
    assert ("No compartas este token con nadie." in err) == shows_guide
    if shows_guide:
        assert json.loads(out)["mcpServers"][moodle_mcp.SERVER_NAME]["env"]["MOODLE_TOKEN"] == FAKE_TOKEN
    else:
        assert not out


@pytest.mark.parametrize("selection, clients", [
    ("claude", ("claude",)),
    ("codex", ("codex",)),
    ("ambos", ("claude", "codex")),
])
def test_setup_browser_and_explicit_clients(setup_mocks, desktop_dir, monkeypatch, capsys, selection, clients):
    desktop_dir.mkdir()
    executable = "/ruta con espacios/moodle-mcp"
    monkeypatch.setattr(
        "sys.argv", ["moodle-mcp-setup", "--navegador", "--cliente", selection, "--local-cmd", executable],
    )

    moodle_mcp.setup_main()

    setup_mocks.browser.assert_called_once_with(SITE_URL, SITE_URL)
    setup_mocks.password.assert_not_called()
    setup_mocks.which.assert_not_called()
    setup_mocks.install.assert_not_called()
    assert setup_mocks.save.call_args_list == [
        call(client, SITE_URL, FAKE_TOKEN, [executable]) for client in clients
    ]
    assert not list(desktop_dir.iterdir())
    out, err = capsys.readouterr()
    assert "¿También usas Claude Desktop?" not in err
    assert not out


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
])
def test_desktop_config_path(monkeypatch, tmp_path, platform, subdirectory):
    monkeypatch.setattr(moodle_mcp.sys, "platform", platform)
    monkeypatch.setattr(moodle_mcp.Path, "home", lambda: tmp_path)

    assert moodle_mcp._desktop_config_dir() == tmp_path / subdirectory


@pytest.mark.parametrize("msix, appdata, expected", [
    (True, None, "msix"),
    (None, False, "appdata"),
    (True, True, "msix"),
    (False, True, "appdata"),
    (False, False, "msix"),
    (None, None, None),
])
def test_desktop_config_path_on_windows(monkeypatch, tmp_path, msix, appdata, expected):
    monkeypatch.setattr(moodle_mcp.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    directories = {
        "msix": tmp_path / "Local" / "Claude-Data" / "claude_a",
        "appdata": tmp_path / "Roaming" / "Claude",
    }
    if msix is not None:
        later_msix = directories["msix"].with_name("claude_z")
        later_msix.mkdir(parents=True)
        if msix:
            (later_msix / "claude_desktop_config.json").touch()
    for name, has_config in (("msix", msix), ("appdata", appdata)):
        if has_config is not None:
            directories[name].mkdir(parents=True)
            if has_config:
                (directories[name] / "claude_desktop_config.json").touch()

    assert moodle_mcp._desktop_config_dir() == directories.get(expected)


@pytest.mark.parametrize("uvx_found", [True, False])
def test_print_desktop_guide_outputs_json_and_instructions(monkeypatch, tmp_path, capsys, uvx_found):
    uvx = str(tmp_path / "uvx")
    monkeypatch.setattr(moodle_mcp.shutil, "which", lambda command: uvx if uvx_found else None)

    moodle_mcp._print_desktop_guide(SITE_URL, FAKE_TOKEN, SERVER_COMMAND, None)

    out, err = capsys.readouterr()
    assert json.loads(out) == {"mcpServers": {moodle_mcp.SERVER_NAME: {
        "command": uvx if uvx_found else r"C:\ruta\a\uvx.exe",
        "args": SERVER_COMMAND[1:],
        "env": {"MOODLE_URL": SITE_URL, "MOODLE_TOKEN": FAKE_TOKEN},
    }}}
    assert "No compartas este token con nadie." in err
    assert FAKE_TOKEN not in err
    assert ("where uvx" in err) == (not uvx_found)


def test_setup_detects_desktop_and_creates_private_config(setup_mocks, desktop_dir, tmp_path, monkeypatch, capsys):
    desktop_dir.mkdir()
    config = desktop_dir / "claude_desktop_config.json"
    uvx = tmp_path / "bin" / "uvx"
    setup_mocks.which.side_effect = lambda command: str(uvx) if command == "uvx" else None
    prompt = "Cierra Claude Desktop por completo (icono junto al reloj > Salir) y presiona Enter para continuar"

    def inputs():
        yield SITE_URL
        assert not config.exists()
        assert prompt in capsys.readouterr().err
        yield ""

    read_input = Mock(side_effect=inputs())
    monkeypatch.setattr("builtins.input", read_input)

    moodle_mcp.setup_main()

    setup_mocks.save.assert_not_called()
    assert read_input.call_count == 2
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
    assert err.splitlines() == [
        f"Moodle configurado en Claude Desktop: {config}",
        "Abre Claude Desktop de nuevo.",
    ]


@pytest.mark.parametrize("selection, cli_clients", [("desktop", ()), ("todos", ("claude", "codex"))])
def test_setup_updates_only_moodle_with_local_executable(
    setup_mocks, desktop_dir, tmp_path, monkeypatch, capsys, selection, cli_clients,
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
    out, err = capsys.readouterr()
    assert "Abre Claude Desktop de nuevo." in err
    assert ("Reinicia el cliente o usa /mcp para reconectar." in err) == bool(cli_clients)
    assert "¿También usas Claude Desktop?" not in err
    assert not out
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
    assert json.loads(out)["mcpServers"][moodle_mcp.SERVER_NAME]["env"]["MOODLE_TOKEN"] == FAKE_TOKEN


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
    assert json.loads(out)["mcpServers"][moodle_mcp.SERVER_NAME]["command"] == r"C:\ruta\a\uvx.exe"

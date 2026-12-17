import base64
import hashlib
from subprocess import CompletedProcess
from unittest.mock import call, patch

import pytest

from moodle_mcp import _decode_mobile_token, token_main


@pytest.mark.parametrize("valid", [True, False])
def test_mobile_token_signature(valid):
    url = "https://moodle.example"
    passport = "passport"
    signed_url = url if valid else "https://other.example"
    signature = hashlib.md5((signed_url + passport).encode(), usedforsecurity=False).hexdigest()
    link = "moodlemobile://token=" + base64.b64encode(f"{signature}:::public:::private".encode()).decode()
    if valid:
        assert _decode_mobile_token(link, passport, "http://moodle.example", url) == "public"
    else:
        with pytest.raises(ValueError, match="firma no coincide"):
            _decode_mobile_token(link, passport, url)


def test_guardar_ambos_builds_cli_arguments(monkeypatch, capsys):
    url = "https://moodle.example"
    executable = "/ruta con espacios/moodle-mcp"
    monkeypatch.setattr("sys.argv", ["moodle-mcp-token", "--guardar", "ambos", "--local-cmd", executable])
    with (
        patch("builtins.input", return_value=url),
        patch("moodle_mcp._password_token", return_value="fake-token"),
        patch("moodle_mcp.subprocess.run", return_value=CompletedProcess([], 0)) as run,
    ):
        token_main()
    quiet = {"stdout": -3, "stderr": -3}
    assert run.call_args_list == [
        call(["claude", "mcp", "get", "moodle-unalm"], **quiet),
        call(["claude", "mcp", "remove", "moodle-unalm", "--scope", "user"], **quiet),
        call(["claude", "mcp", "add", "moodle-unalm", "--scope", "user",
              "-e", f"MOODLE_URL={url}", "-e", "MOODLE_TOKEN=fake-token", "--", executable],
             check=True, **quiet),
        call(["codex", "mcp", "get", "moodle-unalm"], **quiet),
        call(["codex", "mcp", "remove", "moodle-unalm"], **quiet),
        call(["codex", "mcp", "add", "moodle-unalm",
              "--env", f"MOODLE_URL={url}", "--env", "MOODLE_TOKEN=fake-token", "--", executable],
             check=True, **quiet),
    ]
    assert "fake-token" not in capsys.readouterr().out

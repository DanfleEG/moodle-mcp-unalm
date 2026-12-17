from unittest.mock import patch

import httpx
import pytest

from moodle_mcp import subir_a_tarea


@pytest.mark.parametrize("drafts", [0, 1])
def test_upload_requires_drafts(monkeypatch, tmp_path, drafts):
    monkeypatch.setenv("MOODLE_URL", "https://moodle.example")
    monkeypatch.setenv("MOODLE_TOKEN", "fake-token")
    source = tmp_path / "tarea.pdf"
    source.write_bytes(b"file")
    responses = [
        httpx.Response(200, json={"courses": [{"assignments": [{"id": 7, "submissiondrafts": drafts}]}]}),
        httpx.Response(200, json=[{"itemid": 42}]),
        httpx.Response(200, json=[]),
    ]
    with patch("moodle_mcp.httpx.request", side_effect=responses) as request:
        if not drafts:
            with pytest.raises(ValueError, match="requerir confirmación"):
                subir_a_tarea(7, [str(source)])
            assert request.call_count == 1
        else:
            subir_a_tarea(7, [str(source)])
            listing, upload, save = request.call_args_list
            assert listing.kwargs["data"]["wsfunction"] == "mod_assign_get_assignments"
            assert upload.args[1].endswith("/webservice/upload.php")
            assert save.kwargs["data"]["wsfunction"] == "mod_assign_save_submission"
            assert save.kwargs["data"]["plugindata[files_filemanager]"] == 42



def test_uploads_two_files_to_one_draft(monkeypatch, tmp_path):
    monkeypatch.setenv("MOODLE_URL", "https://moodle.example")
    monkeypatch.setenv("MOODLE_TOKEN", "fake-token")
    paths = [tmp_path / "uno.pdf", tmp_path / "dos.pdf"]
    for path in paths:
        path.write_bytes(b"file")
    responses = [
        httpx.Response(200, json={"courses": [{"assignments": [{"id": 7, "submissiondrafts": 1}]}]}),
        httpx.Response(200, json=[{"itemid": 42}]),
        httpx.Response(200, json=[{"itemid": 42}]),
        httpx.Response(200, json=[]),
    ]
    with patch("moodle_mcp.httpx.request", side_effect=responses) as request:
        subir_a_tarea(7, [str(path) for path in paths])
    _, first, second, save = request.call_args_list
    assert first.kwargs["data"]["itemid"] == 0
    assert second.kwargs["data"]["itemid"] == 42
    assert first.kwargs["files"]["file"][0] == "uno.pdf"
    assert second.kwargs["files"]["file"][0] == "dos.pdf"
    assert save.kwargs["data"]["wsfunction"] == "mod_assign_save_submission"
    assert save.kwargs["data"]["plugindata[files_filemanager]"] == 42

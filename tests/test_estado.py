from unittest.mock import patch

import pytest

from moodle_mcp import estado, main


@pytest.fixture
def site_info():
    return {
        "sitename": "Aula de prueba",
        "siteurl": "https://moodle.example",
        "username": "cuenta_prueba",
        "release": "4.5",
    }


def test_estado_reports_site_info_and_function_availability(site_info):
    response = {
        **site_info,
        "userid": 42,
        "functions": [
            {"name": "core_enrol_get_users_courses"},
            {"name": "mod_assign_save_submission"},
            {"name": "core_webservice_get_site_info"},
        ],
    }
    with patch("moodle_mcp._call", return_value=response) as call:
        assert estado() == {
            **site_info,
            "functions": {
                "core_enrol_get_users_courses": True,
                "core_course_get_contents": False,
                "mod_assign_get_assignments": False,
                "mod_assign_save_submission": True,
            },
        }
    call.assert_called_once_with("core_webservice_get_site_info")


@pytest.mark.parametrize(
    ("response", "error", "expected"),
    [
        ({"functions": []}, None, "Moodle: conectado a Aula de prueba como cuenta_prueba\n"),
        ({"functions": None}, None, "Moodle: Moodle devolvió una lista de funciones no válida.\n"),
        ({}, ValueError("Moodle: Acceso denegado.\nConfigura el servicio."),
         "Moodle: Acceso denegado. Configura el servicio.\n"),
    ],
)
def test_main_reports_status_in_background(site_info, capsys, response, error, expected):
    with (
        patch("moodle_mcp._call", return_value={**site_info, **response}, side_effect=error) as call,
        patch("moodle_mcp.threading.Thread") as thread,
        patch("moodle_mcp.mcp.run") as run,
    ):
        main()
        run.assert_called_once_with(transport="stdio")
        call.assert_not_called()
        thread.assert_called_once()
        assert thread.call_args.kwargs["daemon"] is True
        thread.return_value.start.assert_called_once_with()
        thread.return_value.join.assert_not_called()
        thread.call_args.kwargs["target"]()

    call.assert_called_once_with("core_webservice_get_site_info")
    captured = capsys.readouterr()
    assert captured.err == expected
    assert captured.out == ""


def test_estado_propagates_moodle_error():
    with patch("moodle_mcp._call", side_effect=ValueError("Acceso denegado.")):
        with pytest.raises(ValueError, match="Acceso denegado"):
            estado()

import argparse
import base64
import hashlib
import logging
import os
import re
import secrets
import shutil
import subprocess
import sys
import webbrowser
from getpass import getpass
from pathlib import Path, PureWindowsPath
from urllib.parse import quote, quote_plus, unquote, urlencode

import httpx
from mcp.server.fastmcp import FastMCP

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = FastMCP("Moodle")


def _site_url(value):
    try:
        url = httpx.URL(value.strip())
    except httpx.InvalidURL:
        raise ValueError("MOODLE_URL no es válida.") from None
    if url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query or url.fragment:
        raise ValueError("MOODLE_URL debe ser una URL HTTP(S) del sitio Moodle.")
    return str(url).rstrip("/")


def _config():
    url = _site_url(os.environ.get("MOODLE_URL", ""))
    token = os.environ.get("MOODLE_TOKEN", "").strip()
    if not token:
        raise ValueError("Configura MOODLE_TOKEN.")
    return url, token


def _request(method, url, **kwargs):
    try:
        target = httpx.URL(url)
        if target.scheme not in ("http", "https") or not target.host:
            raise httpx.InvalidURL("Se requiere una URL HTTP(S) con host.")
        return httpx.request(method, url, timeout=60, follow_redirects=False, **kwargs)
    except (httpx.InvalidURL, httpx.UnsupportedProtocol):
        raise ValueError("MOODLE_URL no es válida. Usa la URL base HTTP(S) de Moodle.") from None
    except httpx.TimeoutException:
        raise ValueError("Se agotó el tiempo de espera de Moodle. Inténtalo de nuevo.") from None
    except httpx.ConnectError:
        raise ValueError(f"No se pudo conectar con {target.host}. Revisa MOODLE_URL.") from None
    except httpx.HTTPError:
        raise ValueError("Falló la comunicación con Moodle.") from None


def _check_response(response, body, *secrets):
    if isinstance(body, dict) and ("exception" in body or "error" in body or body.get("errorcode")):
        code = str(body.get("errorcode") or "")
        message = str(body.get("message") or body.get("error") or body.get("exception") or "Error del servicio.")
        detail = f"{message} {body.get('debuginfo', '')}".lower()
        message = f"Moodle ({code}): {message}" if code else f"Moodle: {message}"
        for secret in secrets:
            if secret:
                for variant in sorted({secret, quote(secret, safe=""), quote_plus(secret)}, key=len, reverse=True):
                    message = message.replace(variant, "[oculto]")
        if code in ("invalidtoken", "expiredtoken", "tokenexpired") or (
            code == "accessexception" and (
                "token expired" in detail or "session not found or expired" in detail
            )
        ):
            message += (
                " Genera uno nuevo con: "
                "uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-token"
            )
        elif code in ("enablewsdescription", "servicenotavailable") or (
            code == "accessexception" and (
                "web services are not enabled" in detail or "web service is not available" in detail
            )
        ):
            message += " El administrador de Moodle debe habilitar el acceso desde la app móvil."
        raise ValueError(message)
    if not response.is_success:
        raise ValueError(f"Moodle respondió con HTTP {response.status_code}.")


def _json(response, *secrets):
    try:
        body = response.json()
    except ValueError:
        _check_response(response, None)
        raise ValueError("Moodle no devolvió JSON válido.") from None
    _check_response(response, body, *secrets)
    return body


def _call(function, **fields):
    url, token = _config()
    return _call_with_token(url, token, function, **fields)


def _call_with_token(url, token, function, /, **fields):
    response = _request(
        "POST", f"{url}/webservice/rest/server.php",
        data={"wstoken": token, "wsfunction": function, "moodlewsrestformat": "json", **fields},
    )
    if response.status_code == 404:
        raise ValueError("Moodle respondió con HTTP 404 en server.php. Comprueba que MOODLE_URL sea la URL base de Moodle.")
    if response.status_code == 403 and not response.content.strip():
        raise ValueError(
            "Moodle respondió con HTTP 403 en server.php. "
            "Pide al administrador que compruebe si el acceso desde la app móvil está habilitado."
        )
    return _json(response, token)


@mcp.tool()
def estado() -> dict:
    """Comprueba la conexión con Moodle y las funciones disponibles para la cuenta."""
    info = _call("core_webservice_get_site_info")
    fields = ("sitename", "siteurl", "username", "release")
    if not isinstance(info, dict) or not all(isinstance(info.get(field), str) for field in fields):
        raise ValueError("Moodle devolvió información del sitio incompleta.")

    functions = info.get("functions", [])
    if not isinstance(functions, list) or not all(
        isinstance(function, dict) and isinstance(function.get("name"), str) for function in functions
    ):
        raise ValueError("Moodle devolvió una lista de funciones no válida.")
    available = {function["name"] for function in functions}
    required = (
        "core_enrol_get_users_courses",
        "core_course_get_contents",
        "mod_assign_get_assignments",
        "mod_assign_save_submission",
    )
    return {**{field: info[field] for field in fields}, "functions": {name: name in available for name in required}}


@mcp.tool()
def listar_cursos() -> list[dict]:
    """Lista los cursos del usuario autenticado."""
    user = _call("core_webservice_get_site_info")
    courses = _call("core_enrol_get_users_courses", userid=user["userid"])
    return [{key: course[key] for key in ("id", "shortname", "fullname")} for course in courses]


@mcp.tool()
def listar_archivos(course_id: int) -> list[dict]:
    """Enumera los archivos de un curso con su sección y actividad."""
    sections = _call("core_course_get_contents", courseid=course_id)
    return [
        {
            "section": section["name"],
            "module": module["name"],
            "filename": file["filename"],
            "fileurl": file["fileurl"],
            "size": file.get("filesize"),
            "date": file.get("timemodified"),
        }
        for section in sections
        for module in section.get("modules", [])
        for file in module.get("contents", [])
        if file.get("type") == "file" and file.get("fileurl")
    ]


def _safe_name(value):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', "_", value).strip(" .")
    if not name or PureWindowsPath(name).is_reserved():
        raise ValueError("Nombre de archivo o subcarpeta no válido.")
    return name


@mcp.tool()
def descargar(fileurl: str, subcarpeta: str | None = None) -> str:
    """Guarda un archivo de Moodle y devuelve su ruta local."""
    site, token = _config()
    origin = httpx.URL(site)
    try:
        url = httpx.URL(fileurl)
    except httpx.InvalidURL:
        raise ValueError("URL de descarga no válida.") from None
    if url.userinfo or (url.scheme, url.host, url.port) != (origin.scheme, origin.host, origin.port):
        raise ValueError("La URL de descarga debe pertenecer al mismo origen que MOODLE_URL.")

    filename = _safe_name(unquote(url.raw_path.split(b"?", 1)[0].rsplit(b"/", 1)[-1].decode("ascii")))
    root = Path(os.environ.get("MOODLE_DOWNLOAD_DIR", "~/Downloads/moodle")).expanduser().resolve()
    directory = root / _safe_name(subcarpeta) if subcarpeta else root
    if not directory.resolve().is_relative_to(root):
        raise ValueError("La subcarpeta debe estar dentro de MOODLE_DOWNLOAD_DIR.")
    response = _request("GET", url.copy_set_param("token", token))
    if "json" in response.headers.get("content-type", "").lower():
        try:
            body = response.json()
        except ValueError:
            body = None
        _check_response(response, body, token)
    _check_response(response, None)

    directory.mkdir(parents=True, exist_ok=True)
    original = directory / filename
    path = original
    number = 2
    while True:
        try:
            with path.open("xb") as output:
                output.write(response.content)
        except FileExistsError:
            if not path.is_symlink() and path.is_file() and path.read_bytes() == response.content:
                return f"{path} (ya estaba descargado)"
            path = directory / f"{original.stem} ({number}){original.suffix}"
            number += 1
        else:
            return str(path)


@mcp.tool()
def listar_tareas(course_id: int) -> list[dict]:
    """Lista las tareas de un curso."""
    return [
        {key: task[key] for key in ("id", "name", "duedate", "submissiondrafts")}
        for task in _assignments(**{"courseids[0]": course_id})
    ]


def _assignments(**fields):
    result = _call("mod_assign_get_assignments", **fields)
    return [assignment for course in result["courses"] for assignment in course["assignments"]]


@mcp.tool()
def subir_a_tarea(assign_id: int, rutas_locales: list[str]) -> str:
    """Reemplaza todos los archivos del borrador por estos."""
    url, token = _config()
    paths = [Path(route).expanduser() for route in rutas_locales]
    if not paths or not all(path.is_file() for path in paths):
        raise ValueError("Indica al menos una ruta y comprueba que todas apunten a archivos.")
    if len({path.name for path in paths}) != len(paths):
        raise ValueError("Los archivos deben tener nombres distintos.")
    if not any(
        task["id"] == assign_id and task.get("submissiondrafts") in (1, "1")
        for task in _assignments()
    ):
        raise ValueError("La tarea debe permitir borradores y requerir confirmación de envío.")
    itemid = 0
    for path in paths:
        with path.open("rb") as source:
            response = _request(
                "POST", f"{url}/webservice/upload.php",
                data={"token": token, "itemid": itemid},
                files={"file": (path.name, source)},
            )
        files = _json(response, token)
        if not isinstance(files, list) or not files or not isinstance(files[0], dict):
            raise ValueError("Moodle no devolvió el identificador del archivo borrador.")
        returned_itemid = files[0].get("itemid")
        if not returned_itemid or (itemid and str(returned_itemid) != str(itemid)):
            raise ValueError("Moodle devolvió un identificador de borrador inesperado.")
        itemid = returned_itemid
    warnings = _call(
        "mod_assign_save_submission",
        assignmentid=assign_id,
        **{"plugindata[files_filemanager]": itemid},
    )
    if warnings:
        raise ValueError("Moodle devolvió advertencias al guardar la entrega. Revisa la tarea en la web.")
    return "Borrador guardado. Revisa la tarea en Moodle y confirma la entrega en la web."


def main():
    try:
        info = estado()
        message = f"conectado a {info['sitename']} como {info['username']}"
    except ValueError as error:
        message = str(error).removeprefix("Moodle: ")
    print("Moodle:", " ".join(message.splitlines()), file=sys.stderr, flush=True)
    mcp.run(transport="stdio")


def _password_token(url):
    print("Usuario: ", end="", file=sys.stderr, flush=True)
    username = input()
    password = getpass("Contraseña: ")
    response = _request(
        "POST", f"{url}/login/token.php",
        data={"username": username, "password": password, "service": "moodle_mobile_app"},
    )
    result = _json(response, password, username)
    if not isinstance(result, dict) or not result.get("token"):
        raise ValueError("Moodle no devolvió un token.")
    return result["token"]


def _decode_mobile_token(link, passport, *roots):
    prefix = "moodlemobile://token="
    if not link.startswith(prefix):
        raise ValueError("Pega el enlace completo moodlemobile://token=…")
    try:
        encoded = unquote(link[len(prefix):])
        parts = base64.b64decode(encoded, validate=True).decode().split(":::")
    except ValueError:
        raise ValueError("El enlace de Moodle contiene un código inválido.") from None
    if len(parts) not in (2, 3) or not parts[1]:
        raise ValueError("El enlace de Moodle no contiene un token válido.")
    signature, token = parts[:2]
    if not re.fullmatch(r"[0-9a-f]{32}", signature) or not any(
        secrets.compare_digest(signature, hashlib.md5((root + passport).encode(), usedforsecurity=False).hexdigest())
        for root in roots
    ):
        raise ValueError("La firma no coincide. Comprueba la URL base exacta de tu Moodle.")
    return token


def _browser_token(url, supplied_url):
    passport = secrets.token_hex(16)
    query = urlencode({"service": "moodle_mobile_app", "passport": passport, "urlscheme": "moodlemobile"})
    if not webbrowser.open(f"{url}/admin/tool/mobile/launch.php?{query}"):
        raise ValueError("No se pudo abrir el navegador.")
    print(
        "Inicia sesión en Moodle. En Chrome o Firefox, copia el enlace moodlemobile://token=… "
        "del diálogo o búscalo en F12 > Red o Consola. "
        "En Red puedes revisar el encabezado Location de la redirección.",
        file=sys.stderr,
    )
    print("Pega el enlace aquí: ", end="", file=sys.stderr, flush=True)
    https_root = "https://" + supplied_url.split("://", 1)[1]
    return _decode_mobile_token(input().strip(), passport, url, supplied_url, https_root)


def _save_token(client, url, token, command):
    scope = ["--scope", "user"] if client == "claude" else []
    env_flag = "-e" if client == "claude" else "--env"
    base = [client, "mcp"]
    quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if subprocess.run([*base, "get", "moodle"], **quiet).returncode == 0:
            subprocess.run([*base, "remove", "moodle", *scope], **quiet)
        subprocess.run(
            [*base, "add", "moodle", *scope, env_flag, f"MOODLE_URL={url}",
             env_flag, f"MOODLE_TOKEN={token}", "--", *command],
            check=True, **quiet,
        )
    except FileNotFoundError:
        print(f"No se encontró {client}. Usa el token para configurar el cliente a mano.", file=sys.stderr)
        return False
    except (OSError, subprocess.CalledProcessError):
        print(f"No se pudo configurar {client}. Usa el token para configurarlo a mano.", file=sys.stderr)
        return False
    print(f"Moodle configurado en {client}.", file=sys.stderr)
    return True


def _login_parser(description, client_option, client_help):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--navegador", action="store_true", help="inicia sesión en el navegador")
    parser.add_argument(client_option, choices=("claude", "codex", "ambos"), help=client_help)
    parser.add_argument("--local-cmd", metavar="RUTA", help="usa este ejecutable local en vez de uvx")
    return parser


def _prompt_login(navegador):
    try:
        print("MOODLE_URL: ", end="", file=sys.stderr, flush=True)
        supplied_url = input().strip().rstrip("/")
        url = _site_url(supplied_url)
        if navegador:
            try:
                token = _browser_token(url, supplied_url)
            except (ValueError, EOFError, OSError, webbrowser.Error) as error:
                raise ValueError(f"{error} Prueba el modo usuario/contraseña sin --navegador.") from None
        else:
            token = _password_token(url)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    return url, token


def _selected_clients(selection):
    if selection == "ambos":
        return ("claude", "codex")
    return (selection,) if selection else ()


def _server_command(local_cmd):
    if local_cmd:
        return [local_cmd]
    return ["uvx", "--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp"]


def token_main():
    parser = _login_parser("Obtén un token de Moodle.", "--guardar", "configura el cliente MCP")
    args = parser.parse_args()
    url, token = _prompt_login(args.navegador)
    command = _server_command(args.local_cmd)
    clients = _selected_clients(args.guardar)
    saved = [_save_token(client, url, token, command) for client in clients]
    if not saved or not all(saved):
        print(token)


def setup_main():
    parser = _login_parser("Conecta Moodle y configura el MCP.", "--cliente", "elige el cliente MCP")
    args = parser.parse_args()
    url, token = _prompt_login(args.navegador)
    try:
        site = _call_with_token(url, token, "core_webservice_get_site_info")
        if not isinstance(site, dict) or not all(
            isinstance(site.get(key), str) and site[key].strip() for key in ("sitename", "username")
        ):
            raise ValueError("Moodle no devolvió el nombre del sitio y el usuario.")
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print(f"Conectado a {site['sitename']} como {site['username']}", flush=True)

    clients = _selected_clients(args.cliente)
    if not clients:
        clients = [client for client in ("claude", "codex") if shutil.which(client)]
    command = _server_command(args.local_cmd)
    saved = [_save_token(client, url, token, command) for client in clients]
    if not any(saved):
        if not clients:
            print("No se encontró Claude Code ni Codex CLI.", file=sys.stderr)
        print("No compartas este token", file=sys.stderr, flush=True)
        print(token, flush=True)
    print("Reinicia el cliente o usa /mcp para reconectar.", file=sys.stderr)

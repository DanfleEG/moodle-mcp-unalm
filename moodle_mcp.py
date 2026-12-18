import argparse
import base64
import hashlib
import json
import logging
import ntpath
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import webbrowser
from getpass import getpass
from pathlib import Path, PureWindowsPath
from tempfile import NamedTemporaryFile
from urllib.parse import quote, quote_plus, unquote, urlencode

import httpx
from mcp.server.fastmcp import FastMCP

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = FastMCP("Moodle")
SERVER_NAME = "moodle-unalm"
DEFAULT_URL = "https://aula.lamolina.edu.pe"
GIT_SOURCE = "git+https://github.com/DanfleEG/moodle-mcp-unalm"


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
        return httpx.request(method, url, timeout=60, follow_redirects=False, **kwargs)
    except (httpx.InvalidURL, httpx.UnsupportedProtocol):
        raise ValueError("MOODLE_URL no es válida. Usa la URL base HTTP(S) de Moodle.") from None
    except httpx.TimeoutException:
        raise ValueError("Se agotó el tiempo de espera de Moodle. Inténtalo de nuevo.") from None
    except httpx.ConnectError:
        host = httpx.URL(url).host
        raise ValueError(f"No se pudo conectar con {host}. Revisa MOODLE_URL.") from None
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
                f"uvx --python 3.14 --from {GIT_SOURCE} moodle-mcp-setup"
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
    reserved = ntpath.isreserved(name) if hasattr(ntpath, "isreserved") else PureWindowsPath(name).is_reserved()
    if not name or reserved:
        raise ValueError("Nombre de archivo o subcarpeta no válido.")
    return name


@mcp.tool()
def descargar(fileurl: str, subcarpeta: str | None = None, carpeta: str | None = None) -> str:
    r"""Guarda un archivo de Moodle. Usa carpeta para la ruta absoluta elegida por el usuario.
    Usa ~ (~/Desktop/Cursos, ~/Documents) en vez de adivinar C:\Users\...
    En Windows, el Escritorio o Documentos pueden estar en ~/OneDrive. Si la carpeta no existe
    y el usuario no indicó una ruta exacta, prueba allí antes de descargar (p. ej. ~/OneDrive/Escritorio).
    Indica siempre al usuario la ruta final devuelta."""
    site, token = _config()
    origin = httpx.URL(site)
    try:
        url = httpx.URL(fileurl)
    except httpx.InvalidURL:
        raise ValueError("URL de descarga no válida.") from None
    if url.userinfo or (url.scheme, url.host, url.port) != (origin.scheme, origin.host, origin.port):
        raise ValueError("La URL de descarga debe pertenecer al mismo origen que MOODLE_URL.")

    filename = _safe_name(unquote(url.raw_path.split(b"?", 1)[0].rsplit(b"/", 1)[-1].decode("ascii")))
    base = carpeta if carpeta is not None else os.environ.get("MOODLE_DOWNLOAD_DIR", "~/Downloads/moodle")
    root = Path(base).expanduser()
    if carpeta is not None and not root.is_absolute():
        raise ValueError("La carpeta debe ser una ruta absoluta.")
    root = root.resolve()
    directory = root / _safe_name(subcarpeta) if subcarpeta else root
    resolved = directory.resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("La subcarpeta debe estar dentro de la carpeta de descarga.")
    if carpeta is not None:
        home = Path.home().resolve()
        if not root.is_relative_to(home) or any(
            part.startswith(".") or part.lower() == "appdata" for part in resolved.relative_to(home).parts
        ):
            raise ValueError("La carpeta debe estar dentro de tu carpeta de usuario y no en AppData ni en carpetas ocultas.")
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


def _report_startup_status():
    try:
        info = estado()
        message = f"conectado a {info['sitename']} como {info['username']}"
    except ValueError as error:
        message = str(error).removeprefix("Moodle: ")
    print("Moodle:", " ".join(message.splitlines()), file=sys.stderr, flush=True)


def main():
    threading.Thread(target=_report_startup_status, daemon=True).start()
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
        if subprocess.run([*base, "get", SERVER_NAME], **quiet).returncode == 0:
            subprocess.run([*base, "remove", SERVER_NAME, *scope], **quiet)
        subprocess.run(
            [*base, "add", SERVER_NAME, *scope, env_flag, f"MOODLE_URL={url}",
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


def _desktop_config_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Claude"
    if sys.platform == "win32":
        localappdata = os.environ.get("LOCALAPPDATA")
        appdata = os.environ.get("APPDATA")
        candidates = sorted((Path(localappdata) / "Claude-Data").glob("claude_*")) if localappdata else []
        if appdata:
            candidates.append(Path(appdata) / "Claude")
        # shortcut: con varias instalaciones gana la primera con config; si aparece ese caso, dejar elegir la ruta
        for directory in candidates:
            if (directory / "claude_desktop_config.json").is_file():
                return directory
        return next((directory for directory in candidates if directory.is_dir()), None)
    if sys.platform.startswith("linux"):
        return Path.home() / ".config" / "Claude"
    return None


def _reject_json_constant(value):
    raise ValueError(f"Constante JSON no válida: {value}")


def _desktop_entry(url, token, command, local_cmd):
    executable = local_cmd or shutil.which(command[0])
    return {
        "command": os.path.abspath(os.path.expanduser(executable)) if executable else None,
        "args": command[1:],
        "env": {"MOODLE_URL": url, "MOODLE_TOKEN": token},
    }


def _save_desktop_token(directory, url, token, command, local_cmd):
    if directory is None or not directory.is_dir():
        print("No se encontró el directorio de configuración de Claude Desktop.", file=sys.stderr)
        return False

    config_path = directory / "claude_desktop_config.json"
    try:
        entry = _desktop_entry(url, token, command, local_cmd)
        if entry["command"] is None:
            print("No se encontró uvx para Claude Desktop. Usa --local-cmd RUTA.", file=sys.stderr)
            return False
        print(
            "Cierra Claude Desktop por completo (icono junto al reloj > Salir) y presiona Enter para continuar",
            file=sys.stderr, flush=True,
        )
        input()
        try:
            config = json.loads(
                config_path.read_text(encoding="utf-8-sig"), parse_constant=_reject_json_constant,
            )
        except FileNotFoundError:
            config = {}
        if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
            raise ValueError

        config.setdefault("mcpServers", {})[SERVER_NAME] = entry
        contents = json.dumps(config, indent=2, allow_nan=False) + "\n"
        temporary_path = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory, delete=False) as temporary:
                temporary_path = Path(temporary.name)
                temporary.write(contents)
            temporary_path.replace(config_path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    except ValueError:
        print("claude_desktop_config.json no es un JSON de configuración válido. Revisa el archivo.", file=sys.stderr)
        return False
    except (OSError, EOFError):
        print("No se pudo guardar la configuración de Claude Desktop.", file=sys.stderr)
        return False
    print(f"Moodle configurado en Claude Desktop: {config_path}", file=sys.stderr)
    return True


def _print_desktop_guide(url, token, command, local_cmd):
    entry = _desktop_entry(url, token, command, local_cmd)
    print(
        "No se pudo configurar Claude Desktop automáticamente. Hazlo así:\n"
        "1. En Claude Desktop abre Ajustes > Desarrollador > Editar configuración.\n"
        "2. Cierra Claude Desktop por completo (icono junto al reloj > Salir).\n"
        "3. Abre claude_desktop_config.json y pega esto:",
        file=sys.stderr, flush=True,
    )
    missing_uvx = entry["command"] is None
    if missing_uvx:
        entry["command"] = r"C:\ruta\a\uvx.exe"
    print(json.dumps({"mcpServers": {SERVER_NAME: entry}}, indent=2), flush=True)
    print('   Si el archivo ya tiene "mcpServers", agrega solo el bloque "moodle-unalm" dentro.', file=sys.stderr)
    if missing_uvx:
        print('   Busca la ruta con "where uvx" y reemplaza el valor de "command".', file=sys.stderr)
    print("4. Guarda el archivo y abre Claude Desktop.\nNo compartas este token con nadie.", file=sys.stderr)


def _login_parser(description, client_option, client_help, choices=("claude", "codex", "ambos")):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--navegador", action="store_true", help="inicia sesión en el navegador")
    parser.add_argument(client_option, choices=choices, help=client_help)
    parser.add_argument("--local-cmd", metavar="RUTA", help="usa este ejecutable local para el MCP")
    return parser


def _prompt_login(navegador):
    try:
        print(f"URL de Moodle (Enter = UNALM, {DEFAULT_URL}): ", end="", file=sys.stderr, flush=True)
        supplied_url = (input().strip() or DEFAULT_URL).rstrip("/")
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
    if selection == "todos":
        return ("claude", "codex", "desktop")
    if selection == "ambos":
        return ("claude", "codex")
    return (selection,) if selection else ()


def _server_command(local_cmd):
    if local_cmd:
        return [local_cmd]
    return ["uvx", "--python", "3.14", "--from", GIT_SOURCE, "moodle-mcp"]


def _install_server():
    print("Instalando moodle-mcp con Python 3.14 (puede tardar un minuto)...", file=sys.stderr, flush=True)
    try:
        subprocess.run(
            ["uv", "tool", "install", "--python", "3.14", "--force", GIT_SOURCE],
            check=True, stdout=subprocess.DEVNULL,
        )
        directory = Path(subprocess.check_output(
            ["uv", "tool", "dir", "--bin"], text=True, stderr=subprocess.DEVNULL,
        ).strip())
        executable = directory / ("moodle-mcp.exe" if sys.platform == "win32" else "moodle-mcp")
        if executable.is_absolute() and executable.is_file():
            return str(executable)
    except (OSError, subprocess.CalledProcessError):
        pass
    print(
        "No se pudo instalar o localizar moodle-mcp. Se usará uvx. "
        "Si estabas actualizando, cierra Claude Code, Codex y Claude Desktop y vuelve a ejecutar este comando.",
        file=sys.stderr,
    )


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
    parser = _login_parser(
        "Conecta Moodle y configura el MCP.", "--cliente", "elige el cliente MCP",
        choices=("claude", "codex", "desktop", "ambos", "todos"),
    )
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
    print(f"Conectado a {site['sitename']} como {site['username']}", file=sys.stderr, flush=True)

    clients = _selected_clients(args.cliente)
    desktop_dir = _desktop_config_dir() if not clients or "desktop" in clients else None
    if not clients:
        clients = [client for client in ("claude", "codex") if shutil.which(client)]
        if desktop_dir is not None and desktop_dir.is_dir():
            clients.append("desktop")
    local_cmd = args.local_cmd or _install_server()
    command = _server_command(local_cmd)
    saved = [_save_token(client, url, token, command) for client in clients if client != "desktop"]
    desktop_saved = "desktop" in clients and _save_desktop_token(desktop_dir, url, token, command, local_cmd)
    if not desktop_saved and not any(saved):
        _print_desktop_guide(url, token, command, local_cmd)
        return
    if desktop_saved:
        print("Abre Claude Desktop de nuevo.", file=sys.stderr)
    if any(saved):
        print("Reinicia el cliente o usa /mcp para reconectar.", file=sys.stderr)
    if not desktop_saved and args.cliente not in ("claude", "codex", "ambos"):
        print("¿También usas Claude Desktop? (s/N): ", end="", file=sys.stderr, flush=True)
        try:
            answer = input().strip().lower()
        except EOFError:
            return
        if answer in ("s", "sí"):
            _print_desktop_guide(url, token, command, local_cmd)

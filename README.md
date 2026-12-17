# moodle-mcp-unalm

> **Proyecto educativo y sin fines de lucro.** Lo hice aprender sobre MCP y para facilitar el estudio con IA. No se cobra nada ni se busca lucrar con él.
>
> **No es un proyecto oficial** de la Universidad Nacional Agraria La Molina ni está afiliado a ella. Usa solo la API pública de Moodle con tu propia cuenta, y funciona con cualquier Moodle que tenga activada la API móvil.

Moodle MCP conecta tu aula virtual con Claude o Codex. Después de configurarlo, puedes pedirle a la IA que busque material de tus cursos o prepare el borrador de una tarea.

| Herramienta | Qué hace |
| --- | --- |
| `estado` | Comprueba la conexión con Moodle y qué funciones están habilitadas. |
| `listar_cursos` | Muestra los cursos de tu cuenta. |
| `listar_archivos` | Enumera el material de un curso por sección y actividad. |
| `descargar` | Descarga un archivo. Si encuentra una copia idéntica, devuelve su ruta. Si el contenido difiere, guarda una copia numerada, como `apuntes (2).pdf`. |
| `listar_tareas` | Muestra las tareas de un curso y sus fechas de entrega. |
| `subir_a_tarea` | Reemplaza los archivos del borrador de una tarea por los que indiques. |

## Cómo funciona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/arquitectura-dark.apng">
  <img src="docs/arquitectura.apng" alt="Arquitectura de Moodle MCP. Claude y Codex se conectan a un servidor local, que consulta Moodle y guarda las descargas en tu computadora.">
</picture>

[Fuente editable del diagrama](docs/arquitectura.html)

`moodle-mcp-setup` obtiene un token de Moodle con tu usuario y contraseña, comprueba la conexión y configura los clientes que detecta. Claude Code, Codex CLI y Claude Desktop se comunican con el servidor local mediante JSON-RPC por stdio. El servidor usa el token para consultar Moodle por HTTPS, descargar archivos y cargar borradores de tareas.

## Requisitos

En Windows, instala primero Git con `winget install --id Git.Git -e`. Si `winget` no está disponible, descarga Git desde <https://git-scm.com/download/win> (64-bit Git for Windows Setup) e instálalo con las opciones por defecto. Luego abre una terminal nueva. Git es un requisito para instalar y actualizar el servidor desde GitHub. Tras instalarlo, Claude Desktop ejecuta directamente el servidor local.

No necesitas instalar Python: uv lo descarga.

**Instala uv** en una terminal con el comando de tu sistema. Luego abre una terminal nueva para que reconozca `uvx`. [Guía oficial de uv](https://docs.astral.sh/uv/getting-started/installation/).

Linux y macOS

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows PowerShell

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

## Paso 1. Conecta Moodle

Si usas [Claude Desktop](#claude-desktop), ábrelo una vez para que cree su configuración y luego ciérralo por completo. En Windows, elige **Salir** en el icono junto al reloj. Mientras está abierto, Claude Desktop reescribe su configuración.

En Windows, también puedes usar este comando de PowerShell. Cierra Claude Desktop sin cerrar Claude Code:

```powershell
Get-Process claude -ErrorAction SilentlyContinue | Where-Object { $_.Path -notlike "*\.local\bin\*" } | Stop-Process -Force
```

Abre una terminal y ejecuta el comando de configuración.

```sh
uvx --python 3.14 --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-setup
```

Si eres de la UNALM, basta con presionar **Enter** cuando el comando pida la URL de Moodle. Para otra universidad, escribe la URL base exacta de su Moodle. Luego introduce tu usuario y tu contraseña. La contraseña se escribe sin eco.

Reinicia Claude Code o Codex CLI, o usa `/mcp` para reconectar.

Las descargas se guardan en `~/Downloads/moodle` por defecto. Para cambiar la carpeta, configura `MOODLE_DOWNLOAD_DIR` en el entorno del servidor MCP.

## Actualizar

Cierra Claude Desktop y las sesiones de Claude Code o Codex que usen Moodle. Luego vuelve a ejecutar el comando de configuración del [paso 1](#paso-1-conecta-moodle).

## Claude Desktop

Si aún no lo tienes, instala [Claude Desktop](https://claude.ai/download). El comando del [paso 1](#paso-1-conecta-moodle) lo configura automáticamente. Si no lo detecta pero sí configuró Claude Code, pregunta «¿También usas Claude Desktop? (s/N)»; responde `s` para ver la guía.

Si el comando no puede configurar Claude Desktop, muestra una guía con el bloque JSON listo para pegar, con tu token de Moodle. Abre **Ajustes > Desarrollador > Editar configuración** y sigue la guía para agregar la entrada `moodle-unalm` a `mcpServers`.

En Windows, el comando detecta tanto la instalación tradicional (`%APPDATA%\Claude`) como la de Microsoft Store (MSIX), que guarda su configuración en `%LOCALAPPDATA%\Claude-Data\claude_<id>\`. Para abrir el archivo correcto, usa siempre **Editar configuración** desde Claude Desktop.

Ejecuta `uv tool dir --bin` para encontrar la carpeta de `moodle-mcp.exe` en Windows o de `moodle-mcp` en Linux y macOS. Usa la ruta absoluta del ejecutable en `command`.

```json
{
  "mcpServers": {
    "moodle-unalm": {
      "command": "C:\\ruta\\a\\moodle-mcp.exe",
      "args": [],
      "env": {
        "MOODLE_URL": "https://aula.lamolina.edu.pe",
        "MOODLE_TOKEN": "TU_TOKEN"
      }
    }
  }
}
```

Abre Claude Desktop cuando termine la configuración. Si lo abriste para editarla a mano, ciérralo por completo y vuelve a abrirlo.

## Solución de problemas

| Situación | Qué hacer |
| --- | --- |
| Otra universidad | El Moodle debe tener habilitada la app móvil. |
| No se pudo conectar con el servidor | Revisa el dominio en `MOODLE_URL` y comprueba que el aula abra en el navegador. |
| URL inválida o HTTP 404 en `server.php` | Usa la URL base de Moodle con `http://` o `https://`. Incluye la subcarpeta de instalación si existe y quita rutas de cursos o de inicio de sesión. |
| Se agotó el tiempo de espera | Comprueba que el aula responda en el navegador y vuelve a intentarlo. |
| `invalidtoken` o token vencido | Repite el [paso 1](#paso-1-conecta-moodle) para generar otro token y actualizar la configuración. |
| `os error 32` / `failed to remove directory` al iniciar | Cierra Claude Desktop por completo, espera un minuto y vuelve a abrirlo. Si persiste, ejecuta `uv cache clean`. |
| `enablewsdescription`, `servicenotavailable` o HTTP 403 en `server.php` sin detalle | Pide al administrador que revise si está habilitado el acceso desde la app móvil. |
| `Git executable not found` | Instala Git con `winget install --id Git.Git -e`. Si `winget` no está disponible, descarga Git desde <https://git-scm.com/download/win> (64-bit Git for Windows Setup) e instálalo con las opciones por defecto. Luego abre una terminal nueva y repite el [paso 1](#paso-1-conecta-moodle). |
| Moodle no aparece en Claude Desktop | Cierra Claude Desktop por completo y vuelve a abrirlo. En Windows, elige **Salir** en el icono junto al reloj o usa el comando de PowerShell del [paso 1](#paso-1-conecta-moodle). Cerrar la ventana con la X deja la app abierta en la bandeja. Si Moodle sigue sin aparecer, repite el paso 1 y sigue la guía si el comando la muestra. En Windows, el registro está en `%LOCALAPPDATA%\Claude\Logs\mcp.log`. |

## Ejemplos

- «Usa `estado()` para comprobar la conexión con Moodle y qué funciones están habilitadas».
- «Lista mis cursos».
- «Descarga todo el material de mi curso de `<nombre del curso>` y dime qué falta en mi carpeta».
- «Lista mis tareas pendientes y dime cuándo vencen».

## Seguridad

Trata el token como una sesión abierta de Moodle. Quien lo tenga puede usar los permisos que le concede el servicio móvil. Evita compartirlo en chats, capturas o repositorios. Si se expone, revócalo en **Preferencias > Claves de seguridad** si tu Moodle ofrece esa opción. Si no aparece, pide al administrador que lo revoque. Genera el reemplazo como se indica en el [paso 1](#paso-1-conecta-moodle).

`subir_a_tarea` deja un borrador y reemplaza todos sus archivos por los que indiques. Incluye también los archivos anteriores que quieras conservar. La tarea debe requerir confirmación de envío. Cuando el borrador esté listo, revísalo en Moodle y pulsa **Enviar tarea**.

## Contribuir

Si tienes ideas para mejorar el rendimiento, la compatibilidad con otras instalaciones de Moodle o la documentación, puedes abrir un issue o un pull request en GitHub. Cada propuesta se revisa antes de integrarse.

## Licencia

[MIT](LICENSE).

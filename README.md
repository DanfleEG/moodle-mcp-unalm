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
  <img src="docs/arquitectura.apng" alt="Moodle MCP en seis pasos. Al instalar (1–3), el instalador obtiene un token, usa uv para instalar el servidor y registra la ruta y el token en los clientes. Al pedir el sílabo (4–6), Claude o Codex llama al servidor, que consulta Moodle y guarda el archivo en la carpeta que elijas.">
</picture>

[Fuente editable del diagrama](docs/arquitectura.html)

`moodle-mcp-setup` obtiene un token de Moodle con tu usuario y contraseña, comprueba la conexión e instala el servidor con uv y Python 3.14. Guarda la ruta del programa y el token en la configuración de los clientes que detecta. Claude Code, Codex CLI y Claude Desktop se comunican con el servidor local mediante JSON-RPC por stdio. El servidor usa el token para consultar Moodle por HTTPS, descargar archivos y cargar borradores de tareas.

## Instalación

Sigue los pasos en orden. Copia cada comando completo, en una sola línea.

### Paso 1. Instala Git (solo Windows)

En PowerShell:

```powershell
winget install --id Git.Git -e
```

Si `winget` no está disponible, descarga Git desde <https://git-scm.com/download/win> (64-bit Git for Windows Setup) e instálalo con las opciones por defecto. Git se usa para descargar el servidor desde GitHub al instalarlo o actualizarlo.

### Paso 2. Instala uv

uv instala el servidor y descarga Python por su cuenta; no necesitas instalar Python. [Guía oficial de uv](https://docs.astral.sh/uv/getting-started/installation/).

Windows PowerShell

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Linux y macOS

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Cierra la terminal y abre una nueva** para que reconozca `uv` y `uvx`.

### Paso 3. Instala Claude Desktop (si lo usas)

Instala [Claude Desktop](https://claude.ai/download), ábrelo, inicia sesión y luego **ciérralo por completo**: en Windows, clic derecho en el icono junto al reloj > **Salir** (cerrar la ventana con la X no basta). Abrirlo una vez crea su archivo de configuración; mientras está abierto, lo reescribe.

En Windows, también puedes cerrarlo con este comando de PowerShell, que no cierra Claude Code:

```powershell
Get-Process claude -ErrorAction SilentlyContinue | Where-Object { $_.Path -notlike "*\.local\bin\*" } | Stop-Process -Force
```

Si solo usas Claude Code o Codex CLI, sáltate este paso.

### Paso 4. Conecta Moodle

En una terminal nueva:

```sh
uvx --python 3.14 --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-setup
```

1. Si eres de la UNALM, presiona **Enter** cuando pida la URL de Moodle. Para otra universidad, escribe la URL base exacta de su Moodle.
2. Escribe tu usuario y tu contraseña. La contraseña no se ve al escribirla.
3. Espera el mensaje «Instalando moodle-mcp con Python 3.14 (puede tardar un minuto)...». La primera vez descarga Python y las dependencias.
4. Si te pide cerrar Claude Desktop, comprueba que esté cerrado y presiona **Enter**.

### Paso 5. Pruébalo

Abre Claude Desktop, o reinicia Claude Code o Codex CLI (en Claude Code también puedes usar `/mcp` para reconectar). Pide: «Usa `estado()` para comprobar la conexión con Moodle».

Por defecto, las descargas se guardan en `~/Downloads/moodle`. Puedes pedir una subcarpeta dentro de ella («guárdalo en la subcarpeta Estadística»). También puedes pedir cualquier carpeta dentro de tu carpeta de usuario (Escritorio, Documentos, etc.), por ejemplo «guárdalo en `C:\Users\tu_usuario\Desktop\Cursos`». Se excluyen `AppData` y las carpetas ocultas. Para cambiar la carpeta base predeterminada, configura `MOODLE_DOWNLOAD_DIR` en el entorno del servidor MCP.

## Actualizar

Cierra Claude Desktop y las sesiones de Claude Code o Codex que usen Moodle. Luego vuelve a ejecutar el comando de configuración del [paso 4](#paso-4-conecta-moodle).

## Claude Desktop

El comando del [paso 4](#paso-4-conecta-moodle) configura Claude Desktop automáticamente. Si no lo detecta pero sí configuró Claude Code, pregunta «¿También usas Claude Desktop? (s/N)»; responde `s` para ver la guía.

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
| `invalidtoken` o token vencido | Repite el [paso 4](#paso-4-conecta-moodle) para generar otro token y actualizar la configuración. |
| `os error 32` / `failed to remove directory` al iniciar | Cierra Claude Desktop por completo, espera un minuto y vuelve a abrirlo. Si persiste, ejecuta `uv cache clean`. |
| `enablewsdescription`, `servicenotavailable` o HTTP 403 en `server.php` sin detalle | Pide al administrador que revise si está habilitado el acceso desde la app móvil. |
| `Git executable not found` | Instala Git con `winget install --id Git.Git -e`. Si `winget` no está disponible, descarga Git desde <https://git-scm.com/download/win> (64-bit Git for Windows Setup) e instálalo con las opciones por defecto. Luego abre una terminal nueva y repite el [paso 4](#paso-4-conecta-moodle). |
| Moodle no aparece en Claude Desktop | Cierra Claude Desktop por completo y vuelve a abrirlo. En Windows, elige **Salir** en el icono junto al reloj o usa el comando de PowerShell del [paso 3](#paso-3-instala-claude-desktop-si-lo-usas). Cerrar la ventana con la X deja la app abierta en la bandeja. Si Moodle sigue sin aparecer, repite el paso 4 y sigue la guía si el comando la muestra. En Windows, el registro está en `%LOCALAPPDATA%\Claude\Logs\mcp.log`. |

## Ejemplos

- «Usa `estado()` para comprobar la conexión con Moodle y qué funciones están habilitadas».
- «Lista mis cursos».
- «Descarga todo el material de mi curso de `<nombre del curso>` y dime qué falta en mi carpeta».
- «Lista mis tareas pendientes y dime cuándo vencen».

## Seguridad

Trata el token como una sesión abierta de Moodle. Quien lo tenga puede usar los permisos que le concede el servicio móvil. Evita compartirlo en chats, capturas o repositorios. Si se expone, revócalo en **Preferencias > Claves de seguridad** si tu Moodle ofrece esa opción. Si no aparece, pide al administrador que lo revoque. Genera el reemplazo como se indica en el [paso 4](#paso-4-conecta-moodle).

`subir_a_tarea` deja un borrador y reemplaza todos sus archivos por los que indiques. Incluye también los archivos anteriores que quieras conservar. La tarea debe requerir confirmación de envío. Cuando el borrador esté listo, revísalo en Moodle y pulsa **Enviar tarea**.

## Contribuir

Si tienes ideas para mejorar el rendimiento, la compatibilidad con otras instalaciones de Moodle o la documentación, puedes abrir un issue o un pull request en GitHub. Cada propuesta se revisa antes de integrarse.

## Licencia

[MIT](LICENSE).

# moodle-mcp-unalm

> **Proyecto educativo y sin fines de lucro.** Lo hizo un estudiante de la UNALM para aprender sobre MCP y para facilitar el estudio con IA. No se cobra nada ni se busca lucrar con él.
>
> **No es un proyecto oficial** de la Universidad Nacional Agraria La Molina ni está afiliado a ella. Usa solo la API pública de Moodle con tu propia cuenta, y funciona con cualquier Moodle que tenga activada la API móvil.

Moodle MCP conecta tu aula virtual con Claude o Codex. Después de configurarlo, puedes pedirle a la IA que busque material de tus cursos o prepare el borrador de una tarea.

| Herramienta | Qué hace |
| --- | --- |
| `listar_cursos` | Muestra los cursos de tu cuenta. |
| `listar_archivos` | Enumera el material de un curso por sección y actividad. |
| `descargar` | Descarga un archivo. Si encuentra una copia idéntica, devuelve su ruta. Si el contenido difiere, guarda una copia numerada, como `apuntes (2).pdf`. |
| `listar_tareas` | Muestra las tareas de un curso y sus fechas de entrega. |
| `subir_a_tarea` | Reemplaza los archivos del borrador de una tarea por los que indiques. |

## Cómo funciona

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/arquitectura-dark.png">
  <img src="docs/arquitectura.png" alt="Arquitectura de Moodle MCP. Claude y Codex se conectan a un servidor local, que consulta Moodle y guarda las descargas en tu computadora.">
</picture>

Claude Code, Codex CLI y Claude Desktop se comunican con el servidor local por stdio mediante JSON-RPC. El servidor usa el token para consultar Moodle por HTTPS, guardar descargas en tu computadora y cargar archivos al borrador de una tarea. Durante la configuración inicial, `moodle-mcp-token` obtiene el token por navegador o con usuario y contraseña. Con `--guardar`, el token queda en la configuración del cliente, que lo pasa al servidor como variable de entorno.

## Requisitos

**Instala uv** en una terminal con el comando de tu sistema. Luego abre una terminal nueva para que reconozca `uvx`. [Guía oficial de uv](https://docs.astral.sh/uv/getting-started/installation/).

Linux y macOS

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows PowerShell

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**Comprueba que tu Moodle tiene habilitada la API móvil.** Sustituye `https://tu-moodle.edu` por la URL base de tu aula y ejecuta el comando en macOS o Linux. En Windows PowerShell, usa `curl.exe` y coloca el comando en una sola línea, quitando las barras invertidas de continuación.

```sh
curl -fsS 'https://tu-moodle.edu/lib/ajax/service-nologin.php?info=tool_mobile_get_public_config' \
  -H 'Content-Type: application/json' \
  --data '[{"index":0,"methodname":"tool_mobile_get_public_config","args":{}}]'
```

Busca `"enablemobilewebservice":1` en la respuesta. Si aparece `0` o la consulta falla, pregunta al administrador de tu Moodle si el acceso móvil está disponible.

## Paso 1. Conecta Moodle y registra el MCP

**Recomendado para Claude Code y Codex CLI**

Abre una terminal y ejecuta:

```sh
uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-setup
```

Introduce la URL base exacta de tu Moodle, tu usuario y tu contraseña. La contraseña se escribe sin eco. El comando verifica la conexión y registra el servidor `moodle` en los clientes que detecta, reemplazando su configuración anterior. Puedes elegirlos con `--cliente claude`, `--cliente codex` o `--cliente ambos`, y usar `--local-cmd RUTA` para indicar un ejecutable local.

Si aparece `Moodle configurado` para tu cliente, reinícialo o usa `/mcp` para reconectar. Si el registro falla en todos los clientes, el comando muestra el token para seguir el paso 2.

Si prefieres iniciar sesión en el navegador, agrega `--navegador`. Introduce la URL, inicia sesión en el aula y pega el enlace completo `moodlemobile://token=…` en la terminal. En Chrome o Firefox, búscalo en el diálogo del navegador o en **F12 > Red o Consola**. Si tu aula no ofrece este flujo, usa el modo con usuario y contraseña.

**Alternativa manual, también para Claude Desktop**

```sh
uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-token
```

Introduce tus datos o agrega `--navegador` para iniciar sesión en el navegador. Usa el token que imprime el comando para configurar tu cliente en el paso 2.

## Paso 2. Configura tu cliente

Elige el cliente que usas. En los ejemplos, sustituye `https://tu-moodle.edu` por la URL base de tu aula y `TU_TOKEN` por el token del paso 1. Las descargas se guardan en `~/Downloads/moodle` por defecto. Puedes elegir otra carpeta con `MOODLE_DOWNLOAD_DIR`.

### Claude Code

Ejecuta ambos comandos en la terminal. El segundo debe mostrar el servidor `moodle`.

```sh
claude mcp add moodle -e MOODLE_URL=https://tu-moodle.edu -e MOODLE_TOKEN=TU_TOKEN -- uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp
claude mcp list
```

### Codex CLI

```sh
codex mcp add moodle --env MOODLE_URL=https://tu-moodle.edu --env MOODLE_TOKEN=TU_TOKEN -- uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp
codex mcp list
```

También puedes agregar este bloque en `~/.codex/config.toml`.

```toml
[mcp_servers.moodle]
command = "uvx"
args = ["--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp"]
env = { MOODLE_URL = "https://tu-moodle.edu", MOODLE_TOKEN = "TU_TOKEN" }
```

### Claude Desktop

Abre **Ajustes > Desarrollador > Editar configuración**. Según tu sistema, el archivo suele estar en estas rutas.

| Sistema | Ruta |
| --- | --- |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Linux | `~/.config/Claude/claude_desktop_config.json` en instalaciones compatibles. La ruta puede variar según el paquete. |

Agrega `moodle` dentro de `mcpServers`. Si el archivo está vacío, puedes pegar el bloque completo.

```json
{
  "mcpServers": {
    "moodle": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp"],
      "env": {
        "MOODLE_URL": "https://tu-moodle.edu",
        "MOODLE_TOKEN": "TU_TOKEN"
      }
    }
  }
}
```

Cierra Claude Desktop por completo y vuelve a abrirlo. Si la app no encuentra `uvx`, ejecuta `which uvx` en macOS o `where uvx` en el Símbolo del sistema de Windows. Usa la ruta completa en `command`. En JSON, escribe cada barra invertida de Windows como `\\`.

### Solución de problemas

| Error | Qué hacer |
| --- | --- |
| No se pudo conectar con el servidor | Revisa el dominio en `MOODLE_URL` y comprueba que el aula abra en el navegador. |
| URL inválida o HTTP 404 en `server.php` | Usa la URL base de Moodle con `http://` o `https://`. Incluye la subcarpeta de instalación si existe y quita rutas de cursos o de inicio de sesión. |
| Se agotó el tiempo de espera | Comprueba que el aula responda en el navegador y vuelve a intentarlo. |
| `invalidtoken` o token vencido | Ejecuta `uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-setup` para generar otro token y actualizar la configuración. |
| `enablewsdescription`, `servicenotavailable` o HTTP 403 en `server.php` sin detalle | Pide al administrador que revise si está habilitado el acceso desde la app móvil. |

## Ejemplos

- «Usa `estado()` para comprobar la conexión con Moodle y qué funciones están habilitadas».
- «Lista mis cursos».
- «Descarga todo el material de Inferencia Estadística y dime qué falta en mi carpeta».
- «Lista las tareas de Inferencia Estadística y dime cuándo vencen».

## Seguridad

Trata el token como una sesión abierta de Moodle. Quien lo tenga puede usar los permisos que le concede el servicio móvil. Evita compartirlo en chats, capturas o repositorios. Si se expone, revócalo en **Preferencias > Claves de seguridad** si tu Moodle ofrece esa opción. Si no aparece, pide al administrador que lo revoque. Genera el reemplazo como se indica en el [paso 1](#paso-1-conecta-moodle-y-registra-el-mcp).

`subir_a_tarea` deja un borrador y reemplaza todos sus archivos por los que indiques. Incluye también los archivos anteriores que quieras conservar. La tarea debe requerir confirmación de envío. Cuando el borrador esté listo, revísalo en Moodle y pulsa **Enviar tarea**.

## Licencia

[MIT](LICENSE).

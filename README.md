# moodle-mcp-unalm

> **Proyecto educativo y sin fines de lucro.** Lo hizo un estudiante de la UNALM para aprender sobre MCP y para facilitar el estudio con IA. No se cobra nada ni se busca lucrar con él.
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

Abre una terminal y ejecuta el comando de configuración. Si vas a usar [Claude Desktop](#claude-desktop), ábrelo una vez antes de ejecutar el comando.

```sh
uvx --from git+https://github.com/DanfleEG/moodle-mcp-unalm moodle-mcp-setup
```

Si eres de la UNALM, basta con presionar **Enter** cuando el comando pida la URL de Moodle. Para otra universidad, escribe la URL base exacta de su Moodle. Luego introduce tu usuario y tu contraseña. La contraseña se escribe sin eco.

Reinicia Claude Code o Codex CLI, o usa `/mcp` para reconectar.

Las descargas se guardan en `~/Downloads/moodle` por defecto. Para cambiar la carpeta, configura `MOODLE_DOWNLOAD_DIR` en el entorno del servidor MCP.

## Claude Desktop

Instala [Claude Desktop](https://claude.ai/download) y ábrelo una vez para que cree su configuración. Ejecuta el comando del [paso 1](#paso-1-conecta-moodle) y luego cierra Claude Desktop por completo y vuelve a abrirlo.

Si el comando no detectó Claude Desktop, ábrelo una vez para que cree su configuración y repite el [paso 1](#paso-1-conecta-moodle) para que lo detecte. Solo si el comando muestra el token porque ningún cliente quedó configurado, agrega Moodle a mano con el siguiente JSON. En **Ajustes > Desarrollador > Editar configuración**, abre `claude_desktop_config.json` y agrega la entrada `moodle-unalm` a `mcpServers`. Sustituye `TU_TOKEN` por el token que mostró el comando y cambia `MOODLE_URL` si estudias en otra universidad.

Usa la ruta absoluta de `uvx`. Puedes obtenerla con `which uvx` en Linux o macOS, o con `where uvx` en el Símbolo del sistema de Windows. En una ruta de Windows, duplica cada barra invertida en el JSON.

```json
{
  "mcpServers": {
    "moodle-unalm": {
      "command": "/ruta/absoluta/a/uvx",
      "args": ["--from", "git+https://github.com/DanfleEG/moodle-mcp-unalm", "moodle-mcp"],
      "env": {
        "MOODLE_URL": "https://aula.lamolina.edu.pe",
        "MOODLE_TOKEN": "TU_TOKEN"
      }
    }
  }
}
```

Cierra Claude Desktop por completo y vuelve a abrirlo.

## Solución de problemas

| Situación | Qué hacer |
| --- | --- |
| Otra universidad | El Moodle debe tener habilitada la app móvil. |
| No se pudo conectar con el servidor | Revisa el dominio en `MOODLE_URL` y comprueba que el aula abra en el navegador. |
| URL inválida o HTTP 404 en `server.php` | Usa la URL base de Moodle con `http://` o `https://`. Incluye la subcarpeta de instalación si existe y quita rutas de cursos o de inicio de sesión. |
| Se agotó el tiempo de espera | Comprueba que el aula responda en el navegador y vuelve a intentarlo. |
| `invalidtoken` o token vencido | Repite el [paso 1](#paso-1-conecta-moodle) para generar otro token y actualizar la configuración. |
| `enablewsdescription`, `servicenotavailable` o HTTP 403 en `server.php` sin detalle | Pide al administrador que revise si está habilitado el acceso desde la app móvil. |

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

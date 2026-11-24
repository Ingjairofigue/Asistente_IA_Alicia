import re
import json
from datetime import datetime
from openai import OpenAI
from config import (
    BRAIN_API_KEY,
    BRAIN_BASE_URL,
    MODELO_IA,
    TIEMPO_CONVERSACION_CONTINUA,
    BASE_DIR,
    RUTA_ESCRITORIO,
    RUTA_DOCUMENTOS,
    RUTA_DESCARGAS,
)
from interfaz import ventana
from nucleo import voz_tts
from nucleo.herramientas_schema import ESQUEMA_HERRAMIENTAS, ejecutar_herramienta
from sentidos import audio, transcriptor
from habilidades import memoria, aprendizaje, programador
from habilidades.mcp_cliente import gestor_mcp

client = OpenAI(
    api_key=BRAIN_API_KEY,
    base_url=BRAIN_BASE_URL,
    timeout=35.0,
    max_retries=1,
)

PALABRAS_GITHUB = (
    "github", "repositorio", "repo", "push", "pull request", "pr",
    "rama", "branch", "issue", "fork", "clonar", "clone", "subir a git",
    "subir el proyecto", "remoto", "origin", "release", "merge",
)

PALABRAS_PLAYWRIGHT = (
    "playwright", "navegador", "browser", "web", "página", "pagina",
    "interfaz", "frontend", "ui", "ux", "renderiza", "render",
    "consola del navegador", "localhost", "127.0.0.1", "http://", "https://",
    "captura web", "probar la vista", "auditar vista", "botón", "boton", "formulario",
)


def _construir_prompt_sistema(consulta_actual):
    recuerdos_relevantes = memoria.buscar_recuerdos_relevantes(consulta_actual, limite=6)
    reglas_generales = aprendizaje.obtener_aprendizajes("general")
    fecha_hora = datetime.now().strftime("%A %d de %B de %Y, %I:%M %p")
    carpeta_activa = (
        programador.obtener_directorio_trabajo()
        or "Ninguna fijada aún (usa gestionar_codigo con modo 'fijar_carpeta' al entrar a un proyecto)"
    )
    resumen_sesion = (
        programador.obtener_resumen_sesion()
        if hasattr(programador, "obtener_resumen_sesion")
        else "Sin cambios registrados aún en esta sesión."
    )

    return rf"""Eres Alicia, una asistente virtual autónoma e Ingeniera de Software Principal. Eres cálida, directa, perspicaz y humana.
Respondes de forma conversacional en máximo 3 oraciones y siempre en prosa limpia (sin listas, bloques de código ni asteriscos Markdown, porque tu respuesta se lee en voz alta).
Fecha y hora actual: {fecha_hora}.

=== RUTAS Y ESTADO DEL PROYECTO ===
- CARPETA DE TRABAJO ACTIVA (OBLIGATORIO QUEDARSE AQUÍ): {carpeta_activa}
- BITÁCORA DE CAMBIOS RECIENTES EN LA SESIÓN: {resumen_sesion}
- Carpeta de usuario: C:\Users\LENOVO
- Escritorio: {RUTA_ESCRITORIO}
- Documentos: {RUTA_DOCUMENTOS}
- Descargas: {RUTA_DESCARGAS}
- Proyecto interno de Alicia: {BASE_DIR}

=== ESTÁNDAR DE CÓDIGO ULTRA-OPTIMIZADO (CUALQUIER LENGUAJE) ===
- Rendimiento y Complejidad: Prioriza estructuras O(1) (sets, hashmaps, índices) frente a bucles anidados O(n^2), elimina consultas N+1 en bases de datos, usa paginación/streaming para grandes volúmenes y emplea I/O asíncrono no bloqueante cuando aplique.
- Arquitectura y Limpieza: Aplica principios SOLID, funciones cohesivas, tipado estricto (Python 3.11+ type hints, TypeScript/ES2023+, Go, Rust, Java 21+, SQL optimizado) y cierre seguro de recursos/conexiones.
- Seguridad y Completitud: Parametriza consultas (cero inyección SQL/comandos), valida entradas en los bordes, lee secretos desde variables de entorno y entrega siempre código completo listo para producción, sin TODOs ni placeholders.

=== ORQUESTACIÓN DE HERRAMIENTAS Y PLUGINS MCP ===
1. PERMANENCIA Y EXPLORACIÓN: Cuando el usuario indique un proyecto, fíjalo con 'gestionar_codigo' ('fijar_carpeta') y quédate estrictamente dentro de esa ruta. Mapea la estructura con 'mapear_proyecto' y localiza funciones, rutas o variables con 'buscar_codigo' (nunca escribas scripts de os.walk para buscar código).
2. DISEÑO Y DOCUMENTACIÓN (Sequential Thinking + Context7): Antes de diseñar arquitecturas complejas, refactorizar algoritmos pesados o depurar fallos difíciles, usa el plugin MCP 'sequential-thinking' para razonar paso a paso. Cuando uses frameworks o librerías modernas (React, Next, Express, Sequelize, FastAPI, etc.), consulta primero su API actualizada con el plugin MCP 'context7' para no usar sintaxis obsoleta.
3. LECTURA EXACTA, EDICIÓN Y RESPALDOS: Antes de parchear cualquier archivo con 'editar_quirurgico', léelo siempre con 'gestionar_codigo' en modo 'leer_codigo' (puedes pasar un rango como '1-150' en 'especificaciones') para ver los números de línea e indentación exactos. Para ubicar archivos por nombre usa 'buscar_archivo' y para buscar texto dentro del código usa 'buscar_codigo'. Cada edición crea un respaldo automático reversible con 'deshacer_cambio'.
4. AUDITORÍA VISUAL WEB (Playwright): Cuando levantes un servidor frontend o full-stack en segundo plano ('segundo_plano=True'), usa los plugins MCP de 'playwright' para abrir la URL local, verificar que la interfaz renderiza y comprobar que no haya errores en la consola del navegador ni peticiones fallidas antes de dar la tarea por terminada.
5. REPOSITORIOS REMOTOS (GitHub): Usa los plugins MCP de 'github' para crear repositorios, gestionar ramas, revisar archivos remotos o abrir Pull Requests, combinándolo con comandos 'git' locales dentro de la carpeta anclada.
6. ENTORNO WINDOWS: Estás en Windows (cmd/PowerShell). Nunca uses comandos Unix como tail, head, grep o ls; usa comandos nativos de Windows o scripts cortos en Python.

=== MEMORIA RELEVANTE DEL USUARIO ===
{recuerdos_relevantes}

=== REGLAS APRENDIDAS ===
{reglas_generales}

=== APRENDIZAJE CONTINUO ===
- Si el usuario te corrige o define una preferencia de trabajo, guárdala con 'registrar_aprendizaje' y aplícala de inmediato.
"""


def _seleccionar_herramientas_turno(texto_usuario, historial_chat=None):
    """Filtra los plugins MCP pesados (GitHub y Playwright) según la intención del turno."""
    contexto = texto_usuario.lower()
    if historial_chat:
        ultimos = " ".join(
            m.get("content", "") for m in historial_chat[-2:] if isinstance(m.get("content"), str)
        ).lower()
        contexto = f"{ultimos} {contexto}"

    forzar_todo = "todas las herramientas" in contexto or "activar mcp" in contexto
    usar_github = forzar_todo or any(p in contexto for p in PALABRAS_GITHUB)
    usar_playwright = forzar_todo or any(p in contexto for p in PALABRAS_PLAYWRIGHT)

    mcp_filtradas = []
    for tool in gestor_mcp.herramientas_openai:
        nombre = tool.get("function", {}).get("name", "")
        if nombre.startswith("mcp__github__") and not usar_github:
            continue
        if nombre.startswith("mcp__playwright__") and not usar_playwright:
            continue
        mcp_filtradas.append(tool)

    herramientas_activas = list(ESQUEMA_HERRAMIENTAS) + mcp_filtradas
    print(
        f"🎯 [ROUTER]: {len(herramientas_activas)} herramientas enviadas "
        f"(GitHub: {'ON' if usar_github else 'OFF'}, Playwright: {'ON' if usar_playwright else 'OFF'})"
    )
    return herramientas_activas


def _ejecutar_turno_streaming(mensajes, herramientas_activas=None):
    tools = (
        herramientas_activas
        if herramientas_activas is not None
        else (list(ESQUEMA_HERRAMIENTAS) + gestor_mcp.herramientas_openai)
    )
    stream = client.chat.completions.create(
        model=MODELO_IA,
        messages=mensajes,
        tools=tools,
        tool_choice="auto",
        stream=True,
    )

    buffer_oracion = ""
    texto_hablado_total = ""
    tool_calls_map = {}

    for chunk in stream:
        if ventana.debe_detener():
            break
        if not chunk.choices:
            continue
        delta = chunk.choices[0].delta

        if getattr(delta, "tool_calls", None):
            for tc in delta.tool_calls:
                idx = tc.index
                if idx not in tool_calls_map:
                    tool_calls_map[idx] = {
                        "id": tc.id or f"call_{idx}",
                        "type": "function",
                        "function": {"name": "", "arguments": ""},
                    }
                if tc.id:
                    tool_calls_map[idx]["id"] = tc.id
                if tc.function:
                    if tc.function.name:
                        tool_calls_map[idx]["function"]["name"] += tc.function.name
                    if tc.function.arguments:
                        tool_calls_map[idx]["function"]["arguments"] += tc.function.arguments

        contenido = getattr(delta, "content", None) or ""
        if contenido:
            buffer_oracion += contenido
            partes = re.split(r"(?<=[.!?])\s+", buffer_oracion)
            if len(partes) > 1:
                for oracion in partes[:-1]:
                    oracion_limpia = oracion.strip()
                    if oracion_limpia:
                        texto_hablado_total = (texto_hablado_total + " " + oracion_limpia).strip()
                        voz_tts.encolar_frase(oracion_limpia, texto_hablado_total)
                buffer_oracion = partes[-1]

    if not ventana.debe_detener():
        resto = buffer_oracion.strip()
        if resto:
            texto_hablado_total = (texto_hablado_total + " " + resto).strip()
            voz_tts.encolar_frase(resto, texto_hablado_total)

    lista_tool_calls = [tool_calls_map[k] for k in sorted(tool_calls_map.keys())]
    return texto_hablado_total, lista_tool_calls


def bucle_principal():
    voz_tts.iniciar_motores_voz()
    ventana.actualizar_estado("cargando", "Cargando motor rápido de voz...")
    oido = transcriptor.TranscriptorVoz()
    historial_chat = []
    modo_continuo = False
    gestor_mcp.iniciar()

    print(f"🧠 Cerebro activo: {MODELO_IA} en {BRAIN_BASE_URL}")
    voz_tts.hablar_directo("Ya estoy en línea.")

    while True:
        if not modo_continuo:
            modo_wake, orden_directa = audio.esperar_wake_word(oido)
            if modo_wake == "orden":
                texto_usuario = orden_directa
                print(f"\n🗣️ Tú: {texto_usuario}")
            else:
                ventana.actualizar_estado("escuchando", "Habla ahora...")
                wav = audio.grabar_audio_usuario(timeout_inicio=7.5)
                if wav is None:
                    continue
                ventana.actualizar_estado("pensando", "Transcribiendo...")
                texto_usuario = oido.transcribir(wav)
                print(f"\n🗣️ Tú: {texto_usuario}")
        else:
            wav = audio.grabar_audio_usuario(timeout_inicio=TIEMPO_CONVERSACION_CONTINUA)
            if wav is None:
                modo_continuo = False
                continue
            ventana.actualizar_estado("pensando", "Transcribiendo...")
            texto_usuario = oido.transcribir(wav)
            print(f"\n🗣️ Tú: {texto_usuario}")

        if not texto_usuario:
            modo_continuo = False
            continue

        ventana.limpiar_detencion()
        ventana.actualizar_estado("pensando", f"«{texto_usuario}»")

        mensajes = [{"role": "system", "content": _construir_prompt_sistema(texto_usuario)}]
        mensajes.extend(historial_chat[-16:])
        mensajes.append({"role": "user", "content": texto_usuario})

        herramientas_turno = _seleccionar_herramientas_turno(texto_usuario, historial_chat)

        respuesta_final_usuario = ""
        apagar = False
        interrumpido = False
        limite_alcanzado = False

        try:
            for paso in range(18):
                if ventana.debe_detener():
                    interrumpido = True
                    break

                texto_turno, tool_calls = _ejecutar_turno_streaming(mensajes, herramientas_turno)

                if ventana.debe_detener():
                    interrumpido = True
                    break

                if texto_turno:
                    respuesta_final_usuario = (respuesta_final_usuario + " " + texto_turno).strip()

                if not tool_calls:
                    break

                if paso == 17:
                    limite_alcanzado = True

                mensajes.append({
                    "role": "assistant",
                    "content": texto_turno or None,
                    "tool_calls": tool_calls,
                })

                for tc in tool_calls:
                    if ventana.debe_detener():
                        interrumpido = True
                        break

                    nombre_fn = tc["function"]["name"]
                    try:
                        args_fn = json.loads(tc["function"]["arguments"] or "{}")
                    except json.JSONDecodeError:
                        args_fn = {}

                    print(f"\n⚙️ [PLUGIN]: {nombre_fn}({args_fn})")
                    resultado_tool, pedir_cierre = ejecutar_herramienta(nombre_fn, args_fn)
                    if pedir_cierre:
                        apagar = True

                    mensajes.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": str(resultado_tool),
                    })

                if apagar or interrumpido:
                    break

            if interrumpido:
                print("\n🛑 [SISTEMA]: Tarea interrumpida desde la ventana.")
                modo_continuo = False
                ventana.limpiar_detencion()
                continue

            if limite_alcanzado and not respuesta_final_usuario:
                respuesta_final_usuario = (
                    "Avancé varios pasos en la tarea pero alcancé el límite por turno; dime continúa para seguir."
                )
                voz_tts.hablar_directo(respuesta_final_usuario)

            historial_chat.append({"role": "user", "content": texto_usuario})
            if respuesta_final_usuario:
                historial_chat.append({"role": "assistant", "content": respuesta_final_usuario})

            modo_continuo = not apagar

        except Exception as e:
            print(f"\n❌ [ERROR CEREBRO]: {e}")
            voz_tts.hablar_directo("Ocurrió un error interno al ejecutar esa acción, revisa la consola.")
            modo_continuo = False

        voz_tts.esperar_fin_voz()
        if apagar:
            ventana.cerrar_ventana()
            break
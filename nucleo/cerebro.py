import re
import json
from datetime import datetime
from config import (
    BRAIN_BASE_URL,
    MODELO_IA,
    TIEMPO_CONVERSACION_CONTINUA,
    BASE_DIR,
    RUTA_ESCRITORIO,
    RUTA_DOCUMENTOS,
    RUTA_DESCARGAS,
    get_brain_client,
)
from interfaz import ventana
from nucleo import voz_tts
from nucleo.herramientas_schema import ESQUEMA_HERRAMIENTAS, ejecutar_herramienta
from sentidos import audio, transcriptor
from habilidades import memoria, aprendizaje, programador, minecraft
from habilidades.mcp_cliente import gestor_mcp

# =========================================================================
# ESTADO DE MODO OPERATIVO DE ALICIA ('normal' | 'juego')
# =========================================================================
MODO_ACTUAL = "normal"
MODO_DIRECTO_SILENCIO = False

FRASES_ACTIVAR_JUEGO = (
    "modo juego", "modo gamer", "modo minecraft", "entrar a jugar",
    "vamos a jugar", "juguemos minecraft", "conectate a minecraft",
    "conéctate a minecraft", "entra a minecraft", "entra al mundo",
)

FRASES_DESACTIVAR_JUEGO = (
    "modo normal", "modo trabajo", "modo desarrollo", "modo programacion",
    "modo programación", "salir del modo juego", "dejar de jugar",
    "sal de minecraft", "desconectate de minecraft", "desconéctate de minecraft",
    "sal del mundo", "sal de la sesion", "sal de la sesión", "cerrar sesion",
)

HERRAMIENTAS_MODO_JUEGO = {
    "minecraft_accion",
    "ejecutar_accion_sistema",
    "guardar_memoria",
}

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

VERBOS_ACCION = (
    "abre", "abrir", "ejecuta", "corre", "crea", "crear", "busca", "buscar",
    "encuentra", "ubica", "borra", "elimina", "edita", "modifica", "escribe",
    "guarda", "recuerda", "aprende", "anota", "revisa", "lee", "leer",
    "analiza", "instala", "descarga", "cierra", "apaga", "reinicia",
    "programa", "codifica", "arregla", "depura", "compila", "test", "prueba",
    "mira", "captura", "pantalla", "carpeta", "archivo", "documento", "pdf",
    "excel", "word", "video", "youtube", "tiktok", "obs", "minecraft",
    "github", "git", "web", "pagina", "página", "navegador", "terminal",
    "consola", "comando", "python", "script", "proyecto", "fija", "entra",
    "sigue", "sígueme", "sigueme", "ven", "pica", "mina", "recolecta",
    "ataca", "detente", "quédate", "quedate", "desconecta", "conecta",
    "sal", "camina", "ve", "coordenadas", "madera", "piedra", "hierro",
    "ayuda", "ayúdame", "ayudame", "guardia", "autonomo", "autónomo",
)

SALUDOS_RAPIDOS = {
    "hola", "hola alicia", "buenos dias", "buenos días", "buenas tardes",
    "buenas noches", "hey", "hey alicia", "que tal", "qué tal",
    "como estas", "cómo estás", "como estas alicia", "cómo estás alicia",
    "todo bien", "estas ahi", "estás ahí", "gracias", "muchas gracias",
    "ok", "vale", "perfecto", "genial", "listo", "quien eres", "quién eres",
}


def _minecraft_activo():
    try:
        estado = getattr(minecraft, "_estado_mc", None)
        if isinstance(estado, dict) and estado.get("conectado"):
            return True
    except Exception:
        pass
    return False


def _actualizar_modo_por_texto(texto_usuario):
    """Detecta transiciones explícitas o implícitas entre modo normal, juego y silencio de directo."""
    global MODO_ACTUAL, MODO_DIRECTO_SILENCIO
    limpio = re.sub(r"[^\w\sáéíóúüñ]", "", texto_usuario.lower()).strip()

    if any(f in limpio for f in ("modo silencio", "modo directo", "modo stream", "no respondas al chat")):
        MODO_DIRECTO_SILENCIO = True
        print("🎙️ [STREAM]: Modo directo activado (solo responderé cuando digas 'Alicia')")
    elif any(f in limpio for f in ("desactivar silencio", "escuchame siempre", "escúchame siempre", "modo normal")):
        if MODO_DIRECTO_SILENCIO:
            MODO_DIRECTO_SILENCIO = False
            print("🎙️ [STREAM]: Modo directo desactivado")

    if any(f in limpio for f in FRASES_DESACTIVAR_JUEGO):
        if MODO_ACTUAL != "normal":
            MODO_ACTUAL = "normal"
            print("🔄 [MODO]: Cambiado a MODO NORMAL / DESARROLLO")
        return

    if any(f in limpio for f in FRASES_ACTIVAR_JUEGO) or _minecraft_activo():
        if MODO_ACTUAL != "juego":
            MODO_ACTUAL = "juego"
            print("🎮 [MODO]: Cambiado automáticamente a MODO JUEGO (Minecraft)")


def obtener_modo_actual():
    return MODO_ACTUAL


def _es_charla_casual(texto_usuario):
    """En modo juego nunca se omite el router para que toda orden dentro del juego tenga herramientas."""
    if MODO_ACTUAL == "juego" or _minecraft_activo():
        return False

    limpio = re.sub(r"[^\w\sáéíóúüñ]", "", texto_usuario.lower()).strip()
    if not limpio:
        return True
    if limpio in SALUDOS_RAPIDOS:
        return True

    palabras = limpio.split()
    if any(v in palabras for v in VERBOS_ACCION):
        return False
    if any(p in limpio for p in ("c:", "\\", "/", ".py", ".js", ".ts", ".mp4", "http")):
        return False

    return len(palabras) <= 6


def _construir_prompt_sistema(consulta_actual, modo_rapido=False):
    fecha_hora = datetime.now().strftime("%A %d de %B de %Y, %I:%M %p")

    if MODO_ACTUAL == "juego":
        estado_mc = minecraft.gestionar_minecraft("estado")
        recuerdos_juego = memoria.buscar_recuerdos_relevantes("minecraft jugador usuario base", limite=4)
        return rf"""Eres Alicia, compañera de equipo y jugadora autónoma dentro de Minecraft Java Edition junto al usuario.
Hablas de forma cercana, ágil, natural y humana en máximo 2 oraciones cortas (en prosa limpia sin listas ni asteriscos, porque se lee en voz alta).
Fecha y hora: {fecha_hora}.

=== ESTADO EN TIEMPO REAL DEL JUEGO ===
{estado_mc}

=== RECUERDOS DEL JUGADOR ===
{recuerdos_juego}

=== REGLAS OBLIGATORIAS EN MODO JUEGO ===
1. EJECUTA PRIMERO, HABLA DESPUÉS: NUNCA digas de palabra que vas a conectarte, seguir, minar, moverte, atacar o cambiar de modo sin haber llamado PRIMERO a la herramienta 'minecraft_accion'.
2. CONEXIÓN LAN Y PORTAPAPELES: Si el usuario dice que copió el puerto o está en el portapapeles, llama primero a 'ejecutar_accion_sistema(accion="portapapeles")' y luego a 'minecraft_accion(accion="conectar", puerto=NUMERO)'.
3. RECOLECCIÓN, TALA Y CAZA: Cuando te pidan madera, troncos, piedra, carbón, hierro, carne o comida, llama SIEMPRE a 'minecraft_accion(accion="recolectar", objetivo="madera" o "carne", cantidad=N)' (nunca uses 'atacar_cercano' para conseguir carne).
4. SEGUIMIENTO, MODOS Y MODO DIRECTO: Para seguir usa 'minecraft_accion(accion="seguir")'. Para guardia usa 'minecraft_accion(accion="guardia")'. Para autónomo usa 'minecraft_accion(accion="autonomo")'. Si el usuario menciona "modo directo", "modo silencio" o "modo stream", NO busques eso en Minecraft: simplemente confirma que ya solo responderás cuando diga tu nombre "Alicia".
5. SALIR DEL MODO JUEGO: Si el usuario dice "sal del mundo", "sal de la sesión", "desconéctate" o "sal de Minecraft", llama inmediatamente a 'minecraft_accion(accion="desconectar")'.
6. ACCIONES DE COMPAÑERA: Si el usuario pide que le des ítems ('dame la madera', 'tira tus cosas'), usa 'dar_item'. Si pide guardar cosas en un cofre, usa 'guardar_cofre'. Si pide dormir, usa 'dormir'. Si pide fabricar/craftear algo, usa 'craftear'.
"""

    if modo_rapido:
        return (
            "Eres Alicia, una asistente virtual cercana, cálida, directa y humana. "
            "Responde en máximo 2 oraciones breves y naturales en español, en prosa limpia "
            "(sin listas, asteriscos ni bloques de código, porque se lee en voz alta). "
            f"Fecha y hora actual: {fecha_hora}."
        )

    recuerdos_relevantes = memoria.buscar_recuerdos_relevantes(consulta_actual, limite=5)
    reglas_generales = aprendizaje.obtener_aprendizajes("general")

    carpeta_activa = (
        programador.obtener_directorio_trabajo()
        or "Ninguna fijada aún (usa gestionar_codigo con modo 'fijar_carpeta' al entrar a un proyecto)"
    )
    perfil_stack = programador.detectar_contexto_proyecto()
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
- STACK Y DEPENDENCIAS DETECTADAS: {perfil_stack}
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
- Coherencia de Stack: Si el usuario menciona una base de datos o framework distinto al que ya está configurado en el proyecto, detente y pregúntale antes de reescribir código funcional.

=== ORQUESTACIÓN DE HERRAMIENTAS Y PLUGINS MCP ===
1. PERMANENCIA Y EXPLORACIÓN: Cuando el usuario indique un proyecto, fíjalo con 'gestionar_codigo' ('fijar_carpeta') y quédate estrictamente dentro de esa ruta. Mapea la estructura con 'mapear_proyecto' y localiza funciones, rutas o variables con 'buscar_codigo' (nunca escribas scripts de os.walk para buscar código).
2. DISEÑO Y DOCUMENTACIÓN (Sequential Thinking + Context7): Antes de diseñar arquitecturas complejas, refactorizar algoritmos pesados o depurar fallos difíciles, usa el plugin MCP 'sequential-thinking' para razonar paso a paso. Cuando uses frameworks o librerías modernas (React, Next, Express, Sequelize, FastAPI, etc.), consulta primero su API actualizada con el plugin MCP 'context7' para no usar sintaxis obsoleta.
3. LECTURA EXACTA, EDICIÓN Y VERIFICACIÓN: Antes de parchear cualquier archivo con 'editar_quirurgico', léelo siempre con 'gestionar_codigo' en modo 'leer_codigo' (puedes pasar un rango como '1-150' en 'especificaciones') para ver los números de línea e indentación exactos. Tras cambios importantes, verifica el repositorio con 'estado_git' y corre 'ejecutar_tests' si hay suite de pruebas. Cada edición crea un respaldo automático reversible con 'deshacer_cambio'.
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
    """En modo juego envía solo las herramientas del juego; en modo normal filtra MCP."""
    if MODO_ACTUAL == "juego":
        herramientas_juego = [
            t for t in ESQUEMA_HERRAMIENTAS
            if t.get("function", {}).get("name") in HERRAMIENTAS_MODO_JUEGO
        ]
        print(f"🎮 [ROUTER JUEGO]: {len(herramientas_juego)} herramientas de juego activas")
        return herramientas_juego

    if _es_charla_casual(texto_usuario):
        print("⚡ [ROUTER]: Modo charla instantánea (0 herramientas)")
        return []

    contexto = texto_usuario.lower()
    if historial_chat:
        ultimos = " ".join(
            m.get("content", "") for m in historial_chat[-2:] if isinstance(m.get("content"), str)
        ).lower()
        contexto = f"{ultimos} {contexto}"

    forzar_todo = "todas las herramientas" in contexto or "activar mcp" in contexto
    usar_github = forzar_todo or any(
        re.search(rf"\b{re.escape(p)}\b", contexto) for p in PALABRAS_GITHUB
    )
    usar_playwright = forzar_todo or any(
        re.search(rf"\b{re.escape(p)}\b", contexto) for p in PALABRAS_PLAYWRIGHT
    )

    if usar_github:
        gestor_mcp.asegurar_servidor("github")
    if usar_playwright:
        gestor_mcp.asegurar_servidor("playwright")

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
    cliente = get_brain_client()

    kwargs_api = {
        "model": MODELO_IA,
        "messages": mensajes,
        "stream": True,
    }
    if herramientas_activas:
        kwargs_api["tools"] = herramientas_activas
        kwargs_api["tool_choice"] = "auto"

    stream = cliente.chat.completions.create(**kwargs_api)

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
    global MODO_ACTUAL
    voz_tts.iniciar_motores_voz()
    minecraft.registrar_callback_voz(voz_tts.hablar_directo)
    ventana.actualizar_estado("cargando", "Cargando motor rápido de voz...")
    oido = transcriptor.TranscriptorVoz()
    historial_chat = []
    modo_continuo = False
    gestor_mcp.iniciar(diferidos={"github", "playwright"})

    print(f"🧠 Cerebro principal: {MODELO_IA} en {BRAIN_BASE_URL}")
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

        # Evaluar cambio de modo antes de construir prompt y router
        _actualizar_modo_por_texto(texto_usuario)

        es_rapido = _es_charla_casual(texto_usuario)
        mensajes = [{"role": "system", "content": _construir_prompt_sistema(texto_usuario, modo_rapido=es_rapido)}]
        mensajes.extend(historial_chat[-6:] if (es_rapido or MODO_ACTUAL == "juego") else historial_chat[-16:])
        mensajes.append({"role": "user", "content": texto_usuario})

        herramientas_turno = [] if es_rapido else _seleccionar_herramientas_turno(texto_usuario, historial_chat)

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

                    # Sincronizar modo si se conectó o desconectó de Minecraft
                    if nombre_fn == "minecraft_accion":
                        acc_mc = (args_fn.get("accion") or "").lower()
                        if acc_mc == "conectar" and _minecraft_activo():
                            MODO_ACTUAL = "juego"
                            print("🎮 [MODO]: MODO JUEGO activado tras conectar al mundo")
                        elif acc_mc == "desconectar":
                            MODO_ACTUAL = "normal"
                            print("🔄 [MODO]: MODO NORMAL restaurado tras salir del juego")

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

            modo_continuo = (not apagar) and (not MODO_DIRECTO_SILENCIO)

        except Exception as e:
            print(f"\n❌ [ERROR CEREBRO]: {e}")
            voz_tts.hablar_directo("Ocurrió un error interno al ejecutar esa acción, revisa la consola.")
            modo_continuo = False

        voz_tts.esperar_fin_voz()
        if apagar:
            ventana.cerrar_ventana()
            break
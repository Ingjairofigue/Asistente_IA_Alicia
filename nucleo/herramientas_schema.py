import importlib
from habilidades import (
    sistema,
    archivos,
    graficos,
    diagramas,
    lector_docs,
    ejecutor_python,
    memoria,
    aprendizaje,
    programador,
    terminal_dev,
    control_visual,
    minecraft,
)
from habilidades.mcp_cliente import gestor_mcp
from sentidos import vision


def _cargar_modulo_web():
    """Detecta automáticamente el módulo de búsqueda web dentro de habilidades/."""
    for candidato in ("web", "busqueda", "internet", "buscador", "navegador", "tavily"):
        try:
            return importlib.import_module(f"habilidades.{candidato}")
        except ImportError:
            continue
    return None


web = _cargar_modulo_web()

ESQUEMA_HERRAMIENTAS = [
    {
        "type": "function",
        "function": {
            "name": "gestionar_codigo",
            "description": (
                "Herramienta de Ingeniería de Software para navegar proyectos, mapear arquitectura multi-lenguaje, "
                "buscar archivos o código, leer con números de línea, crear código consciente del contexto del repo, "
                "aplicar ediciones quirúrgicas con respaldo y validación de tipos/linter, auditar, revisar Git y correr tests."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {
                        "type": "string",
                        "enum": [
                            "fijar_carpeta",
                            "mapear_proyecto",
                            "buscar_archivo",
                            "buscar_codigo",
                            "leer_codigo",
                            "crear_archivo",
                            "editar_quirurgico",
                            "auditar",
                            "deshacer_cambio",
                            "estado_git",
                            "ejecutar_tests",
                        ],
                        "description": (
                            "fijar_carpeta: ancla la carpeta del proyecto y detecta stack/dependencias; "
                            "mapear_proyecto: muestra árbol y símbolos (clases, funciones, rutas, tablas); "
                            "buscar_archivo: busca archivos por nombre/extensión; "
                            "buscar_codigo: busca texto/regex dentro del código; "
                            "leer_codigo: lee un archivo con números de línea (usa 'especificaciones' para rango ej. '1-150'); "
                            "crear_archivo: crea o sobrescribe un archivo usando el contexto del proyecto; "
                            "editar_quirurgico: reemplaza un bloque exacto con backup y validación; "
                            "auditar: valida sintaxis, tipos/linter y seguridad; "
                            "deshacer_cambio: restaura el último respaldo de un archivo; "
                            "estado_git: revisa rama, archivos modificados y diff; "
                            "ejecutar_tests: corre pytest, npm test, go test o cargo test."
                        ),
                    },
                    "ruta_archivo": {
                        "type": "string",
                        "description": "Ruta del archivo o carpeta del proyecto.",
                    },
                    "especificaciones": {
                        "type": "string",
                        "description": "Requisitos técnicos, rango de líneas, filtro de tests o término de búsqueda.",
                    },
                    "bloque_buscar": {
                        "type": "string",
                        "description": "Fragmento exacto de código existente a reemplazar (solo en 'editar_quirurgico').",
                    },
                    "bloque_reemplazar": {
                        "type": "string",
                        "description": "Nuevo bloque de código limpio que sustituirá al anterior (solo en 'editar_quirurgico').",
                    },
                },
                "required": ["modo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_terminal_dev",
            "description": (
                "Ejecuta comandos reales en la terminal del sistema dentro del proyecto (git, npm, pip, pytest, node, python, docker, etc.)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "comando": {
                        "type": "string",
                        "description": "Comando exacto a ejecutar en terminal.",
                    },
                    "directorio": {
                        "type": "string",
                        "description": "Carpeta del proyecto donde correrá el comando.",
                    },
                    "segundo_plano": {
                        "type": "boolean",
                        "description": "True para servidores web o procesos continuos (ej. npm run dev, uvicorn).",
                    },
                },
                "required": ["comando"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ver_pantalla",
            "description": "Captura y analiza dinámicamente la pantalla o ventana activa mediante UI Automation y visión.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pregunta": {
                        "type": "string",
                        "description": "Qué deseas observar, leer o verificar en pantalla.",
                    },
                    "modo": {
                        "type": "string",
                        "enum": ["ventana_activa", "pantalla_completa", "zoom_cursor", "inspeccionar_ui"],
                        "description": "Alcance de la inspección visual.",
                    },
                },
                "required": ["pregunta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "interactuar_pantalla",
            "description": "Controla el ratón, teclado y ventanas en pantalla con precisión quirúrgica.",
            "parameters": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": [
                            "clic",
                            "doble_clic",
                            "clic_derecho",
                            "mover",
                            "escribir",
                            "atajo",
                            "enfocar_ventana",
                            "desplazar_arriba",
                            "desplazar_abajo",
                        ],
                        "description": "Acción de control visual a ejecutar.",
                    },
                    "objetivo": {
                        "type": "string",
                        "description": "Texto del botón/campo o descripción visual del elemento.",
                    },
                    "texto": {
                        "type": "string",
                        "description": "Texto a escribir o combinación de teclas (ej. 'ctrl+s').",
                    },
                    "presionar_enter": {
                        "type": "boolean",
                        "description": "True para presionar Enter tras escribir.",
                    },
                },
                "required": ["accion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_accion_sistema",
            "description": "Ejecuta acciones rápidas de Windows: abrir programas, reproducir en YouTube, buscar en Google, leer portapapeles o apagar.",
            "parameters": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": ["abrir", "youtube", "buscar_web", "portapapeles", "apagar"],
                    },
                    "parametro": {
                        "type": "string",
                        "description": "Nombre del programa, canción o búsqueda.",
                    },
                },
                "required": ["accion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_internet",
            "description": "Busca información actualizada en la web sobre documentación, errores o noticias.",
            "parameters": {
                "type": "object",
                "properties": {
                    "consulta": {"type": "string"},
                },
                "required": ["consulta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_archivo",
            "description": "Crea, edita o elimina documentos ofimáticos o de texto (.docx, .xlsx, .txt, .md).",
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {"type": "string", "enum": ["crear", "editar", "eliminar"]},
                    "especificacion": {
                        "type": "string",
                        "description": "Formato 'ruta_o_nombre | instrucciones detalladas'.",
                    },
                },
                "required": ["modo", "especificacion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_grafico",
            "description": "Genera dashboards y gráficas estadísticas en Excel (.xlsx), PNG o Word.",
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {"type": "string", "enum": ["crear", "editar", "eliminar"]},
                    "especificacion": {
                        "type": "string",
                        "description": "Formato 'archivo.xlsx | descripción de datos y gráficas'.",
                    },
                },
                "required": ["modo", "especificacion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crear_diagrama",
            "description": "Genera diagramas UML, ER o de arquitectura en PNG mediante Mermaid.",
            "parameters": {
                "type": "object",
                "properties": {
                    "archivo": {"type": "string"},
                    "instruccion": {"type": "string"},
                },
                "required": ["archivo", "instruccion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "leer_documento",
            "description": "Lee y extrae texto o tablas de PDF, Word, Excel, PowerPoint o código, o lista documentos recientes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "referencia": {
                        "type": "string",
                        "description": "Nombre/ruta del documento o 'listar' para ver recientes.",
                    },
                    "consulta": {"type": "string"},
                },
                "required": ["referencia"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_python",
            "description": "Ejecuta código Python en un entorno local aislado para cálculos, análisis o automatización.",
            "parameters": {
                "type": "object",
                "properties": {
                    "codigo": {"type": "string"},
                },
                "required": ["codigo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "guardar_memoria",
            "description": "Guarda datos importantes del usuario, proyectos o decisiones técnicas en memoria persistente.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dato": {"type": "string"},
                    "categoria": {"type": "string"},
                },
                "required": ["dato"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_aprendizaje",
            "description": "Guarda preferencias de estilo de código, convenciones o correcciones del usuario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {"type": "string"},
                    "regla": {"type": "string"},
                },
                "required": ["categoria", "regla"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "minecraft_accion",
            "description": (
                "Conecta y controla a Alicia como jugadora autónoma dentro de Minecraft Java Edition: "
                "entrar al mundo, modos autonomo/guardia/quieto, seguir, recolectar bloques, entregar ítems al jugador, "
                "guardar cosas en cofres, dormir en cama, craftear ítems básicos, atacar mobs o ver estado."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": [
                            "conectar",
                            "desconectar",
                            "estado",
                            "autonomo",
                            "guardia",
                            "quieto",
                            "seguir",
                            "ir_a",
                            "recolectar",
                            "dar_item",
                            "guardar_cofre",
                            "dormir",
                            "craftear",
                            "atacar_cercano",
                            "chat",
                            "detener",
                        ],
                        "description": (
                            "Acción en Minecraft: 'conectar', 'desconectar', 'estado', 'autonomo', 'guardia', 'quieto', "
                            "'seguir', 'recolectar' (mina bloques/árboles), 'dar_item' (se acerca y tira ítems al jugador), "
                            "'guardar_cofre' (deposita materiales en cofre cercano), 'dormir' (se acuesta en cama), "
                            "'craftear' (fabrica tablones, palos, mesa, antorchas, pico, espada), 'ir_a', 'atacar_cercano', 'chat', 'detener'."
                        ),
                    },
                    "objetivo": {
                        "type": "string",
                        "description": "Bloque a picar, ítem a entregar/craftear (ej. 'madera', 'piedra', 'pico', 'todo'), mensaje de chat o jugador.",
                    },
                    "cantidad": {
                        "type": "integer",
                        "description": "Cantidad de bloques a recolectar o ítems a craftear (por defecto 1).",
                    },
                    "puerto": {
                        "type": "integer",
                        "description": "Puerto LAN del mundo de Minecraft. Por defecto 25565.",
                    },
                    "host": {
                        "type": "string",
                        "description": "IP del servidor Minecraft (por defecto 127.0.0.1).",
                    },
                    "x": {"type": "number"},
                    "y": {"type": "number"},
                    "z": {"type": "number"},
                },
                "required": ["accion"],
            },
        },
    },
]


def _ejecutar_busqueda_web(consulta):
    if web is not None:
        for fn_nombre in ("buscar_en_internet", "buscar_web", "buscar", "consultar_web"):
            fn = getattr(web, fn_nombre, None)
            if callable(fn):
                return fn(consulta)
    if hasattr(sistema, "buscar_google"):
        return sistema.buscar_google(consulta)
    return "No hay módulo de búsqueda web disponible."


def ejecutar_herramienta(nombre, args):
    args = args or {}

    if nombre.startswith("mcp__"):
        return gestor_mcp.ejecutar_tool(nombre, args), False

    if nombre == "gestionar_codigo":
        return (
            programador.gestionar_codigo(
                modo=args.get("modo", ""),
                ruta_archivo=args.get("ruta_archivo", ""),
                especificaciones=args.get("especificaciones", ""),
                bloque_buscar=args.get("bloque_buscar", ""),
                bloque_reemplazar=args.get("bloque_reemplazar", ""),
            ),
            False,
        )

    if nombre == "ejecutar_terminal_dev":
        return (
            terminal_dev.ejecutar_comando_dev(
                comando=args.get("comando", ""),
                directorio=args.get("directorio", ""),
                segundo_plano=bool(args.get("segundo_plano", False)),
            ),
            False,
        )

    if nombre == "ver_pantalla":
        return (
            vision.leer_pantalla(
                pregunta=args.get("pregunta", "Describe qué hay en pantalla."),
                modo=args.get("modo", "ventana_activa"),
            ),
            False,
        )

    if nombre == "interactuar_pantalla":
        return (
            control_visual.interactuar_pantalla(
                accion=args.get("accion", "clic"),
                objetivo=args.get("objetivo", ""),
                texto=args.get("texto", ""),
                presionar_enter=bool(args.get("presionar_enter", False)),
            ),
            False,
        )

    if nombre == "ejecutar_accion_sistema":
        acc = (args.get("accion") or "").strip().lower()
        param = args.get("parametro", "")
        if acc == "apagar":
            return "Cerrando sesión del asistente.", True
        if acc == "youtube":
            return sistema.reproducir_youtube(param), False
        if acc == "buscar_web":
            return sistema.buscar_google(param), False
        if acc == "portapapeles":
            return sistema.leer_portapapeles(), False
        return sistema.abrir_programa(param), False

    if nombre == "buscar_internet":
        return _ejecutar_busqueda_web(args.get("consulta", "")), False

    if nombre == "gestionar_archivo":
        return archivos.gestionar_archivo(args.get("modo", "crear"), args.get("especificacion", "")), False

    if nombre == "gestionar_grafico":
        return graficos.gestionar_grafico(args.get("modo", "crear"), args.get("especificacion", "")), False

    if nombre == "crear_diagrama":
        return diagramas.crear_diagrama_visual(args.get("archivo", "diagrama.png"), args.get("instruccion", "")), False

    if nombre == "leer_documento":
        return lector_docs.leer_documento_profundo(args.get("referencia", ""), args.get("consulta", "")), False

    if nombre == "ejecutar_python":
        return ejecutor_python.ejecutar_codigo_python(args.get("codigo", "")), False

    if nombre == "guardar_memoria":
        return memoria.guardar_recuerdo(args.get("dato", ""), args.get("categoria", "general")), False

    if nombre == "registrar_aprendizaje":
        return aprendizaje.guardar_aprendizaje(args.get("categoria", "general"), args.get("regla", "")), False

    if nombre == "minecraft_accion":
        return (
            minecraft.gestionar_minecraft(
                accion=args.get("accion", "estado"),
                objetivo=args.get("objetivo", ""),
                cantidad=int(args.get("cantidad", 1)),
                puerto=int(args.get("puerto", 25565)),
                host=args.get("host", "127.0.0.1"),
                x=args.get("x"),
                y=args.get("y"),
                z=args.get("z"),
            ),
            False,
        )

    return f"Herramienta '{nombre}' no reconocida.", False
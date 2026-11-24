from interfaz import ventana
from sentidos import vision
from habilidades.mcp_cliente import gestor_mcp
from habilidades import (
    memoria,
    busqueda,
    sistema,
    archivos,
    graficos,
    aprendizaje,
    control_visual,
    lector_docs,
    diagramas,
    ejecutor_python,
    programador,
    terminal_dev,
)

ESQUEMA_HERRAMIENTAS = [
    {
        "type": "function",
        "function": {
            "name": "buscar_internet",
            "description": "Busca información actualizada en internet (noticias, estadísticas reales, precios, dólar, clima, deportes).",
            "parameters": {
                "type": "object",
                "properties": {
                    "consulta": {"type": "string", "description": "Consulta optimizada para buscador web."}
                },
                "required": ["consulta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "leer_documento",
            "description": "Lee y analiza documentos existentes (PDF, Word .docx, Excel .xlsx, .txt, .csv, código) en Descargas, Escritorio o Documentos, o lista los archivos recientes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "archivo": {"type": "string", "description": "Nombre aproximado o ruta del archivo (o 'listar' para ver documentos recientes)."},
                    "consulta": {"type": "string", "description": "Qué información específica extraer o resumir del documento."},
                },
                "required": ["archivo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "interactuar_pantalla",
            "description": "Manos quirúrgicas en Windows: ubica botones, pestañas, enlaces o campos mediante UI Automation y visión calibrada, hace clic exacto, escribe texto Unicode sin errores, enfoca ventanas o ejecuta atajos.",
            "parameters": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": [
                            "clic",
                            "doble_clic",
                            "clic_derecho",
                            "escribir",
                            "mover",
                            "desplazar_arriba",
                            "desplazar_abajo",
                            "enfocar_ventana",
                            "atajo",
                        ],
                    },
                    "objetivo": {
                        "type": "string",
                        "description": "Nombre o descripción del botón/campo (ej. 'barra de búsqueda', 'Enviar'), título de ventana (en 'enfocar_ventana') o combinación (en 'atajo', ej. 'ctrl+s').",
                    },
                    "texto": {"type": "string", "description": "Texto a escribir cuando accion es 'escribir'."},
                    "presionar_enter": {"type": "boolean", "description": "Si debe presionar Enter después de escribir o hacer clic."},
                },
                "required": ["accion", "objetivo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_grafico",
            "description": "Crea, edita o elimina gráficos estadísticos numéricos (barras, pastel, líneas) en Excel o PNG. NO usar para diagramas UML.",
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {"type": "string", "enum": ["crear", "editar", "eliminar"]},
                    "archivo": {"type": "string", "description": "Nombre o ruta del archivo (ej. 'ventas.xlsx', 'reporte.png')."},
                    "instruccion": {"type": "string", "description": "Descripción completa de los datos numéricos, categorías y tipos de gráficas."},
                },
                "required": ["modo", "archivo", "instruccion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_archivo",
            "description": "Crea, edita o elimina archivos de documentos o código (.docx, .xlsx sin gráficas, .txt, .py, .md, .html).",
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {"type": "string", "enum": ["crear", "editar", "eliminar"]},
                    "archivo": {"type": "string", "description": "Nombre o ruta del archivo."},
                    "instruccion": {"type": "string", "description": "Contenido a generar o cambios a aplicar."},
                },
                "required": ["modo", "archivo", "instruccion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "abrir_programa_o_web",
            "description": "Abre cualquier aplicación instalada en Windows, una URL, o hace una búsqueda directa en YouTube o Google.",
            "parameters": {
                "type": "object",
                "properties": {
                    "objetivo": {"type": "string", "description": "Nombre del programa, URL, 'youtube: búsqueda' o 'google: búsqueda'."}
                },
                "required": ["objetivo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_accion_sistema",
            "description": "Controla el volumen, reproducción multimedia, ventanas o apaga a Alicia.",
            "parameters": {
                "type": "object",
                "properties": {
                    "accion": {
                        "type": "string",
                        "enum": [
                            "subir_volumen",
                            "bajar_volumen",
                            "silenciar",
                            "pausar_musica",
                            "siguiente_cancion",
                            "anterior_cancion",
                            "cerrar_ventana",
                            "minimizar_todo",
                            "cerrar_asistente",
                        ],
                    }
                },
                "required": ["accion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "usar_portapapeles",
            "description": "Lee el texto que el usuario copió con Ctrl+C o copia un texto nuevo al portapapeles.",
            "parameters": {
                "type": "object",
                "properties": {
                    "operacion": {"type": "string", "enum": ["leer", "copiar"]},
                    "texto": {"type": "string", "description": "Texto a copiar cuando operacion es 'copiar'."},
                },
                "required": ["operacion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mirar_pantalla",
            "description": "Vista dinámica y precisa: analiza la ventana activa enfocada, toda la pantalla, hace zoom alrededor del cursor o lista los controles interactivos reales con coordenadas.",
            "parameters": {
                "type": "object",
                "properties": {
                    "pregunta": {"type": "string", "description": "Qué debe observar, leer o responder sobre la pantalla."},
                    "modo": {
                        "type": "string",
                        "enum": ["ventana_activa", "pantalla_completa", "zoom_cursor", "inspeccionar_ui"],
                        "description": "Alcance visual: 'ventana_activa' (por defecto, enfocado y nítido), 'pantalla_completa', 'zoom_cursor' (detalle fino) o 'inspeccionar_ui' (árbol de controles).",
                    },
                },
                "required": ["pregunta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_memoria",
            "description": "Guarda un dato personal del usuario a largo plazo o busca recuerdos anteriores.",
            "parameters": {
                "type": "object",
                "properties": {
                    "operacion": {"type": "string", "enum": ["guardar", "buscar"]},
                    "texto": {"type": "string", "description": "Dato a guardar o tema a buscar en memoria."},
                },
                "required": ["operacion", "texto"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "registrar_aprendizaje",
            "description": "Guarda una regla o preferencia permanente cuando el usuario corrige a Alicia o le enseña cómo prefiere sus gráficas, archivos o respuestas.",
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {"type": "string", "enum": ["graficos", "archivos", "general"]},
                    "regla": {"type": "string", "description": "Regla clara y generalizada para aplicar en el futuro."},
                },
                "required": ["categoria", "regla"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "crear_diagrama",
            "description": "Genera diagramas de software, diagramas de clases UML, entidad-relación, mapas conceptuales o diagramas de flujo en formato PNG real.",
            "parameters": {
                "type": "object",
                "properties": {
                    "archivo": {"type": "string", "description": "Nombre del archivo PNG (ej. 'Diagrama_Clases_Cuevana.png')."},
                    "instruccion": {"type": "string", "description": "Descripción detallada de las clases, atributos, relaciones y estructura del diagrama."},
                },
                "required": ["archivo", "instruccion"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_python",
            "description": "Comodín universal: escribe y ejecuta código Python para resolver cualquier tarea sin herramienta dedicada (unir/dividir PDFs, generar códigos QR, cálculos complejos, convertir archivos, manipular imágenes o datos). Ya tiene predefinidas las variables ESCRITORIO, DOCUMENTOS y DESCARGAS.",
            "parameters": {
                "type": "object",
                "properties": {
                    "descripcion": {"type": "string", "description": "Qué hace el script en una frase corta."},
                    "codigo": {"type": "string", "description": "Código Python completo y funcional. Usa las variables ESCRITORIO, DOCUMENTOS o DESCARGAS para guardar archivos."},
                    "archivo_salida": {"type": "string", "description": "Nombre opcional del archivo generado en Escritorio para abrirlo automáticamente al terminar."},
                },
                "required": ["descripcion", "codigo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "gestionar_codigo",
            "description": "Herramienta especializada de Ingeniería de Software: mapea el grafo de arquitectura de un proyecto (clases, funciones, dependencias, notas # WHY), crea archivos de código limpio con validación automática de sintaxis, aplica parches quirúrgicos por bloques con respaldo o audita código existente.",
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
                        ],
                        "description": "Acción de ingeniería: fijar_carpeta, mapear_proyecto, buscar_archivo (por nombre), buscar_codigo (texto/regex dentro de archivos), leer_codigo (con números de línea y rango opcional en especificaciones), crear_archivo, editar_quirurgico, auditar o deshacer_cambio.",
                    },
                    "ruta_archivo": {
                        "type": "string",
                        "description": "Ruta o nombre del archivo de código (o ruta de carpeta cuando modo es 'mapear_proyecto'; vacío mapea el proyecto actual).",
                    },
                    "especificaciones": {
                        "type": "string",
                        "description": "Requerimientos técnicos detallados cuando modo es 'crear_archivo'.",
                    },
                    "bloque_buscar": {
                        "type": "string",
                        "description": "Fragmento exacto de código existente a reemplazar cuando modo es 'editar_quirurgico'.",
                    },
                    "bloque_reemplazar": {
                        "type": "string",
                        "description": "Nuevo bloque de código limpio que reemplaza a 'bloque_buscar'.",
                    },
                },
                "required": ["modo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ejecutar_comando_dev",
            "description": "Ejecuta comandos de desarrollo, pruebas y control de versiones en la terminal dentro de un proyecto (git status/diff/commit, pytest, unittest, npm test, npm run build, pip list, ruff, node). Úsalo siempre para verificar que el código generado compila y pasa las pruebas.",
            "parameters": {
                "type": "object",
                "properties": {
                    "comando": {
                        "type": "string",
                        "description": "Comando de consola a ejecutar (ej. 'pytest -v', 'git status', 'npm test').",
                    },
                    "directorio": {
                        "type": "string",
                        "description": "Ruta o nombre de la carpeta del proyecto (vacío usa el proyecto actual).",
                    },
                    "segundo_plano": {
                        "type": "boolean",
                        "description": "Pon true SOLO para arrancar servidores persistentes (ej. 'python app.py', 'uvicorn', 'npm run dev') sin bloquear la terminal.",
                    },
                },
                "required": ["comando"],
            },
        },
    },
]


def obtener_esquema_completo():
    return ESQUEMA_HERRAMIENTAS + gestor_mcp.herramientas_openai


def ejecutar_herramienta(nombre, args):
    if nombre.startswith("mcp__"):
        ventana.actualizar_estado("pensando", f"Plugin MCP: {nombre.split('__')[-1]}...")
        return gestor_mcp.ejecutar_tool(nombre, args), False

    if nombre == "buscar_internet":
        consulta = args.get("consulta", "")
        ventana.actualizar_estado("pensando", f"Investigando: {consulta}...")
        return busqueda.buscar_internet(consulta), False

    elif nombre == "leer_documento":
        archivo = args.get("archivo", "listar")
        consulta = args.get("consulta", "")
        ventana.actualizar_estado("pensando", f"Leyendo {archivo}...")
        return lector_docs.leer_documento_profundo(archivo, consulta), False

    elif nombre == "interactuar_pantalla":
        accion = args.get("accion", "clic")
        objetivo = args.get("objetivo", "")
        texto = args.get("texto", "")
        enter = bool(args.get("presionar_enter", False))
        ventana.actualizar_estado("pensando", f"Interactuando con {objetivo}...")
        return control_visual.interactuar_pantalla(accion, objetivo, texto, enter), False

    elif nombre == "gestionar_grafico":
        modo = args.get("modo", "crear")
        archivo = args.get("archivo", "graficas.xlsx")
        instruccion = args.get("instruccion", "")
        ventana.actualizar_estado("pensando", f"{modo.capitalize()}ndo gráfica...")
        return graficos.gestionar_grafico(modo, f"{archivo} | {instruccion}"), False

    elif nombre == "crear_diagrama":
        archivo = args.get("archivo", "diagrama.png")
        instruccion = args.get("instruccion", "")
        ventana.actualizar_estado("pensando", "Dibujando diagrama UML...")
        return diagramas.crear_diagrama_visual(archivo, instruccion), False

    elif nombre == "gestionar_archivo":
        modo = args.get("modo", "crear")
        archivo = args.get("archivo", "documento.docx")
        instruccion = args.get("instruccion", "")
        ventana.actualizar_estado("pensando", f"{modo.capitalize()}ndo archivo...")
        return archivos.gestionar_archivo(modo, f"{archivo} | {instruccion}"), False

    elif nombre == "abrir_programa_o_web":
        objetivo = args.get("objetivo", "")
        sistema.abrir_programa_o_web(objetivo)
        return f"Programa o web '{objetivo}' abierto.", False

    elif nombre == "ejecutar_accion_sistema":
        accion = args.get("accion", "")
        if accion == "cerrar_asistente":
            return "Cerrando asistente.", True
        sistema.ejecutar_accion(accion)
        return f"Acción '{accion}' ejecutada.", False

    elif nombre == "ejecutar_python":
        desc = args.get("descripcion", "Ejecutando script")
        cod = args.get("codigo", "")
        arch_out = args.get("archivo_salida", "")
        ventana.actualizar_estado("pensando", f"Ejecutando Python: {desc}...")
        return ejecutor_python.ejecutar_codigo_python(cod, desc, arch_out), False

    elif nombre == "usar_portapapeles":
        op = args.get("operacion", "leer")
        if op == "copiar":
            sistema.copiar_portapapeles(args.get("texto", ""))
            return "Texto copiado al portapapeles.", False
        contenido = sistema.leer_portapapeles()
        return contenido if contenido else "El portapapeles está vacío.", False

    elif nombre == "mirar_pantalla":
        pregunta = args.get("pregunta", "Describe qué hay en pantalla.")
        modo = args.get("modo", "ventana_activa")
        ventana.actualizar_estado("pensando", "Observando tu pantalla...")
        return vision.leer_pantalla(pregunta, modo=modo), False

    elif nombre == "gestionar_memoria":
        op = args.get("operacion", "guardar")
        txt = args.get("texto", "")
        if op == "buscar":
            return memoria.buscar_recuerdos_relevantes(txt), False
        return memoria.guardar_recuerdo(txt), False

    elif nombre == "gestionar_codigo":
        modo = args.get("modo", "auditar")
        ruta = args.get("ruta_archivo", "")
        espec = args.get("especificaciones", "")
        buscar = args.get("bloque_buscar", "")
        reemplazar = args.get("bloque_reemplazar", "")
        ventana.actualizar_estado("pensando", f"Código ({modo})...")
        return programador.gestionar_codigo(modo, ruta, espec, buscar, reemplazar), False

    elif nombre == "ejecutar_comando_dev":
        cmd = args.get("comando", "")
        dir_trabajo = args.get("directorio", "")
        bg = bool(args.get("segundo_plano", False))
        ventana.actualizar_estado("pensando", f"Ejecutando: {cmd[:35]}...")
        return terminal_dev.ejecutar_comando_dev(cmd, dir_trabajo, segundo_plano=bg), False

    elif nombre == "registrar_aprendizaje":
        cat = args.get("categoria", "general")
        reg = args.get("regla", "")
        aprendizaje.registrar_aprendizaje(cat, reg)
        return f"Aprendizaje guardado en '{cat}': {reg}", False

    return f"Herramienta '{nombre}' no reconocida.", False
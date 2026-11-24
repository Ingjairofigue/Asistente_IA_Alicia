# Mapa de Arquitectura del Proyecto: Asistente_IA
Generado: 2026-11-22 18:37

## `config.py`
- **Dependencias:** os, ctypes, dotenv
- **Funciones:** _obtener_carpeta_windows(csidl, respaldo)

## `interfaz.py`
- **Dependencias:** tkinter, math, time, ctypes, os
- **Funciones:** actualizar_estado(nuevo_estado, texto), actualizar_volumen(volumen), cerrar_ventana(), _mezclar_color(rgb_fg, rgb_bg, alfa), iniciar_gui()

## `main.py`
- **Dependencias:** os, sys, threading, nucleo.cerebro, interfaz

## `prueba_mic.py`
- **Dependencias:** pyaudio, numpy, wave, pygame

## `habilidades\__init__.py`

## `habilidades\aprendizaje.py`
- **Dependencias:** os, json, config
- **Funciones:** _cargar_datos(), _guardar_datos(datos), registrar_aprendizaje(categoria, regla), obtener_aprendizajes(categoria)

## `habilidades\archivos.py`
- **Dependencias:** os, re, json, openai, docx, docx.shared, openpyxl, openpyxl.styles, config, habilidades.aprendizaje
- **Funciones:** resolver_ruta_archivo(referencia, buscar_existente), _convertir_valor_excel(val_str), _leer_archivo(ruta), _agregar_negritas_word(parrafo, texto), _escribir_archivo(ruta, contenido), gestionar_archivo(modo, especificacion)

## `habilidades\busqueda.py`
- **Funciones:** buscar_internet(consulta)

## `habilidades\control_visual.py`
- **Dependencias:** time, pyautogui, sentidos.vision, habilidades.sistema
- **Funciones:** interactuar_pantalla(accion, objetivo, texto, presionar_enter)

## `habilidades\diagramas.py`
- **Dependencias:** os, re, base64, urllib.request, urllib.error, openai, config, habilidades.archivos
- **Funciones:** _limpiar_mermaid(texto), _descargar_png_mermaid(codigo_mermaid, ruta_salida), crear_diagrama_visual(archivo, instruccion)

## `habilidades\ejecutor_python.py`
- **Dependencias:** os, sys, subprocess, config, habilidades.archivos
- **Funciones:** ejecutar_codigo_python(codigo, descripcion, archivo_salida)

## `habilidades\graficos.py`
- **Dependencias:** os, re, json, openai, openpyxl, openpyxl.styles, openpyxl.chart, openpyxl.chart.label, matplotlib, matplotlib.pyplot, docx, docx.shared
- **Funciones:** _extraer_json(texto), _limpiar_y_desaturar_datos(spec), _construir_excel_con_graficos(ruta, spec), _construir_imagen_matplotlib(ruta_img, spec), _construir_word_con_grafico(ruta_docx, spec), _editar_graficos_excel(ruta, instruccion), gestionar_grafico(modo, especificacion)

## `habilidades\lector_docs.py`
- **Dependencias:** os, docx, openpyxl, config, habilidades.archivos
- **Funciones:** listar_documentos_recientes(limite), leer_documento_profundo(referencia, consulta)

## `habilidades\mcp_cliente.py`
- **Dependencias:** os, re, json, asyncio, threading, contextlib, config
- **Clases:** GestorMCP(__init__, iniciar, _conectar_servidores, ejecutar_tool)

## `habilidades\memoria.py`
- **Dependencias:** os, re, math, sqlite3, datetime, collections, config
- **Funciones:** _conectar(), _migrar_txt_si_existe(), _tokenizar(texto), guardar_recuerdo(texto), buscar_recuerdos_relevantes(consulta, limite), cargar_memoria()

## `habilidades\programador.py`
- **Dependencias:** os, re, ast, sys, shutil, subprocess, py_compile, datetime, openai, config, habilidades.archivos
- **Funciones:** fijar_directorio_trabajo(ruta_carpeta), obtener_directorio_trabajo(), normalizar_ruta_usuario(ruta_limpia), _resolver_ruta_codigo(ruta_ref, buscar_existente), _limpiar_bloque_codigo(texto), _crear_respaldo(ruta_archivo), validar_sintaxis_y_estilo(ruta_archivo), _analizar_archivo_python(ruta), _analizar_archivo_generico(ruta), mapear_arquitectura_proyecto(ruta_proyecto), escribir_codigo_profesional(ruta_archivo, especificaciones), editar_codigo_quirurgico(ruta_archivo, bloque_buscar, bloque_reemplazar), gestionar_codigo(modo, ruta_archivo, especificaciones, bloque_buscar, bloque_reemplazar)
- **Notas de diseño (# WHY):** " in linea: | ", 1)[1].strip()) | Crear carpetas dentro del try evita que un error de permisos tumbe el ciclo agéntico | ' (o '// WHY:') solo en decisiones arquitectónicas clave, nunca comentarios obvios.

## `habilidades\sistema.py`
- **Dependencias:** os, ctypes, subprocess, urllib.parse, webbrowser, pyautogui, habilidades.archivos
- **Funciones:** indexar_programas(), leer_portapapeles(), copiar_portapapeles(texto), abrir_programa_o_web(objetivo), ejecutar_accion(accion)

## `habilidades\terminal_dev.py`
- **Dependencias:** os, re, subprocess, config, habilidades.programador
- **Funciones:** _resolver_directorio_trabajo(directorio), _es_comando_seguro(comando), ejecutar_comando_dev(comando, directorio, timeout_seg, segundo_plano)
- **Notas de diseño (# WHY):** Si aún no hay carpeta activa y entramos a un proyecto externo, queda anclada automáticamente | Impide que Git escale hacia C:\Users\LENOVO\.git y confunda el repositorio del proyecto

## `interfaz\__init__.py`

## `interfaz\ventana.py`
- **Dependencias:** tkinter, math, time, ctypes, os
- **Funciones:** actualizar_estado(nuevo_estado, texto), actualizar_volumen(volumen), cerrar_ventana(), _mezclar_color(rgb_fg, rgb_bg, alfa), iniciar_gui()

## `nucleo\__init__.py`

## `nucleo\cerebro.py`
- **Dependencias:** re, json, datetime, openai, config, interfaz, nucleo, nucleo.herramientas_schema, sentidos, habilidades, nucleo.herramientas_schema, habilidades
- **Funciones:** _construir_prompt_sistema(consulta_actual), _ejecutar_turno_streaming(mensajes), bucle_principal()

## `nucleo\herramientas_schema.py`
- **Dependencias:** interfaz, sentidos, habilidades.mcp_cliente, habilidades
- **Funciones:** obtener_esquema_completo(), ejecutar_herramienta(nombre, args)

## `nucleo\voz_tts.py`
- **Dependencias:** os, queue, threading, asyncio, edge_tts, pygame, config, interfaz
- **Funciones:** _worker_sintesis(), _worker_reproductor(), iniciar_motores_voz(), encolar_frase(frase, subtitulo), esperar_fin_voz(), hablar_directo(texto)

## `respaldo_anterior\audio.py`
- **Dependencias:** pyaudio, numpy, wave, openwakeword, openwakeword.model, interfaz
- **Funciones:** inicializar_sistema(), abrir_microfono(rate, chunk), esperar_wake_word(), grabar_audio_usuario(silencio_maximo, archivo_salida, umbral_volumen)

## `respaldo_anterior\herramientas.py`
- **Dependencias:** os, re, json, ctypes, subprocess, urllib.parse, webbrowser, pyautogui, openai, dotenv
- **Funciones:** _obtener_carpeta_especial(csidl, respaldo), indexar_programas(), leer_portapapeles(), copiar_portapapeles(texto), cargar_memoria(), guardar_recuerdo(texto), buscar_internet(consulta), _resolver_ruta_archivo(referencia, es_edicion), _leer_archivo_existente(ruta), _agregar_texto_con_negritas(parrafo, texto), _escribir_archivo(ruta, contenido), gestionar_archivo(modo, especificacion), abrir_programa_o_web(objetivo), ejecutar_accion(accion)

## `respaldo_anterior\interfaz.py`
- **Dependencias:** tkinter, math, time, ctypes, os
- **Funciones:** actualizar_estado(nuevo_estado, texto), actualizar_volumen(volumen), cerrar_ventana(), _mezclar_color(rgb_fg, rgb_bg, alfa), iniciar_gui()

## `respaldo_anterior\main.py`
- **Dependencias:** os, sys, re, queue, threading, datetime, faster_whisper, asyncio, edge_tts, pygame, openai, dotenv
- **Funciones:** worker_sintesis_tts(), worker_reproductor_audio(), hablar_directo(texto), procesar_stream_ia(mensajes), iniciar_asistente()

## `respaldo_anterior\vision.py`
- **Dependencias:** os, shutil, urllib.request, PIL, pytesseract
- **Funciones:** preparar_idiomas(), leer_pantalla()

## `sentidos\__init__.py`

## `sentidos\audio.py`
- **Dependencias:** re, time, wave, pyaudio, numpy, config, interfaz
- **Funciones:** inicializar_sistema(), abrir_microfono(rate, chunk), _guardar_wav(ruta, frames, rate), esperar_wake_word(oido), grabar_audio_usuario(silencio_maximo, archivo_salida, umbral_volumen, timeout_inicio)

## `sentidos\transcriptor.py`
- **Dependencias:** faster_whisper, config
- **Clases:** TranscriptorVoz(__init__, transcribir)

## `sentidos\vision.py`
- **Dependencias:** os, io, json, base64, urllib.request, urllib.error, pyautogui, pytesseract, config
- **Funciones:** _ocr_local(captura), _captura_base64(max_ancho, calidad), _consultar_gemini_nativo(b64_jpeg, prompt, modelo, json_mode), leer_pantalla(pregunta), localizar_elemento_pantalla(descripcion_objetivo)

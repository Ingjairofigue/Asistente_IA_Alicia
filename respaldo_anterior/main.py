import os
import sys

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.chdir(os.path.dirname(os.path.abspath(__file__)))

if sys.stdout is None:
    sys.stdout = open("alis.log", "w", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = sys.stdout

import re
import queue
import threading
from datetime import datetime
from faster_whisper import WhisperModel
import asyncio
import edge_tts
import pygame
from openai import OpenAI
from dotenv import load_dotenv
import audio
import herramientas
import vision
import interfaz

# 1. Cargar las credenciales
load_dotenv()
DEEPSEEK_KEY = os.getenv("DEEPSEEK_KEY")

# 2. Configurar el "Cerebro"
client = OpenAI(api_key=DEEPSEEK_KEY, base_url="https://api.deepseek.com/v1")

pygame.mixer.init()

# 3. Colas para el pipeline de Voz en Streaming
cola_texto = queue.Queue()
cola_audio = queue.Queue()

def worker_sintesis_tts():
    """Convierte cada oración a MP3 en paralelo mientras otra oración se reproduce."""
    contador = 0
    voz = "es-CO-SalomeNeural"
    
    while True:
        frase, subtitulo_acumulado = cola_texto.get()
        try:
            contador += 1
            archivo_temp = f"tts_stream_{contador}.mp3"
            
            async def generar():
                comunicar = edge_tts.Communicate(frase, voz)
                await comunicar.save(archivo_temp)
                
            asyncio.run(generar())
            cola_audio.put((archivo_temp, subtitulo_acumulado))
        except Exception as e:
            print(f"⚠️ Error sintetizando voz: {e}")
        finally:
            cola_texto.task_done()

def worker_reproductor_audio():
    """Reproduce los fragmentos de audio uno tras otro sin pausas y borra los temporales."""
    while True:
        archivo_temp, subtitulo_acumulado = cola_audio.get()
        try:
            interfaz.actualizar_estado("hablando", subtitulo_acumulado)
            pygame.mixer.music.load(archivo_temp)
            pygame.mixer.music.play()
            
            while pygame.mixer.music.get_busy():
                pygame.time.Clock().tick(15)
                
            pygame.mixer.music.unload()
            if os.path.exists(archivo_temp):
                os.remove(archivo_temp)
        except Exception as e:
            print(f"⚠️ Error reproduciendo audio: {e}")
        finally:
            cola_audio.task_done()

def hablar_directo(texto):
    """Envía una frase directa al pipeline de voz y espera a que termine."""
    print(f"🌸 Alis: {texto}")
    cola_texto.put((texto, texto))
    cola_texto.join()
    cola_audio.join()

def procesar_stream_ia(mensajes):
    """Lee la respuesta de DeepSeek token por token, envía oraciones a voz y captura etiquetas."""
    stream = client.chat.completions.create(
        model="deepseek-chat",
        messages=mensajes,
        stream=True
    )
    
    buffer = ""
    subtitulo_acumulado = ""
    consulta_busqueda = None
    accion_archivo = None
    acciones = []
    recuerdos = []
    programas_abrir = []
    textos_copiar = []
    
    for chunk in stream:
        delta = chunk.choices[0].delta.content or ""
        if not delta:
            continue
        buffer += delta
        
        while "[" in buffer and "]" in buffer:
            inicio = buffer.index("[")
            fin = buffer.index("]", inicio)
            
            texto_previo = buffer[:inicio].strip()
            etiqueta = buffer[inicio + 1:fin].strip()
            buffer = buffer[fin + 1:]
            
            if texto_previo:
                subtitulo_acumulado = (subtitulo_acumulado + " " + texto_previo).strip()
                print(f"🌸 Alis (stream): {texto_previo}")
                cola_texto.put((texto_previo, subtitulo_acumulado))
                
            etiqueta_upper = etiqueta.upper()
            if etiqueta_upper.startswith("BUSCAR:"):
                consulta_busqueda = etiqueta.split(":", 1)[1].strip()
            elif etiqueta_upper.startswith("ARCHIVO_CREAR:"):
                accion_archivo = ("crear", etiqueta.split(":", 1)[1].strip())
            elif etiqueta_upper.startswith("ARCHIVO_EDITAR:"):
                accion_archivo = ("editar", etiqueta.split(":", 1)[1].strip())
            elif etiqueta_upper.startswith("GUARDAR:"):
                recuerdos.append(etiqueta.split(":", 1)[1].strip())
            elif etiqueta_upper.startswith("ACCION:"):
                acciones.append(etiqueta.split(":", 1)[1].strip())
            elif etiqueta_upper.startswith("ABRIR:"):
                programas_abrir.append(etiqueta.split(":", 1)[1].strip())
            elif etiqueta_upper.startswith("COPIAR:"):
                textos_copiar.append(etiqueta.split(":", 1)[1].strip())
                
        if consulta_busqueda or accion_archivo:
            break
            
        if "[" not in buffer:
            partes = re.split(r'(?<=[.!?])\s+', buffer)
            if len(partes) > 1:
                for oracion in partes[:-1]:
                    oracion = oracion.strip()
                    if oracion:
                        subtitulo_acumulado = (subtitulo_acumulado + " " + oracion).strip()
                        print(f"🌸 Alis (stream): {oracion}")
                        cola_texto.put((oracion, subtitulo_acumulado))
                buffer = partes[-1]
                
    if not consulta_busqueda and not accion_archivo:
        resto = re.sub(r'\[.*?\]', '', buffer).strip()
        if resto:
            subtitulo_acumulado = (subtitulo_acumulado + " " + resto).strip()
            print(f"🌸 Alis (final): {resto}")
            cola_texto.put((resto, subtitulo_acumulado))
            
    return consulta_busqueda, accion_archivo, recuerdos, acciones, programas_abrir, textos_copiar, subtitulo_acumulado

def iniciar_asistente():
    threading.Thread(target=worker_sintesis_tts, daemon=True).start()
    threading.Thread(target=worker_reproductor_audio, daemon=True).start()

    interfaz.actualizar_estado("cargando", "Cargando motor rápido de voz...")
    print("Cargando modelo faster-whisper (int8)...")
    modelo_whisper = WhisperModel("small", device="cpu", compute_type="int8")

    historial_chat = []

    hablar_directo("Ya estoy en línea.")
    
    while True:
        interfaz.actualizar_estado("esperando", "Di 'Alexa' cuando me necesites.")
        
        if audio.esperar_wake_word():
            interfaz.actualizar_estado("escuchando", "Habla ahora...")
            archivo_wav = audio.grabar_audio_usuario()
            
            interfaz.actualizar_estado("pensando", "Transcribiendo...")
            print("✍️ Transcribiendo con faster-whisper...")
            segmentos, _ = modelo_whisper.transcribe(
                archivo_wav,
                language="es",
                beam_size=5,
                vad_filter=True,
                initial_prompt="Alis, conversación en español."
            )
            texto_usuario = " ".join(seg.text for seg in segmentos).strip()
            
            print(f"\n🗣️ Tú: {texto_usuario}")
            
            if not texto_usuario:
                print("No escuché bien, volviendo a dormir...")
                continue
                
            interfaz.actualizar_estado("pensando", f"«{texto_usuario}»")

            contexto_extra = ""
            texto_lower = texto_usuario.lower()

            # 1. Lectura del portapapeles (Ctrl + C)
            triggers_clip = [
                "portapapeles", "copié", "copie", "texto copiado",
                "resume esto", "traduce esto", "corrige esto", "explica esto"
            ]
            if any(t in texto_lower for t in triggers_clip):
                contenido_clip = herramientas.leer_portapapeles()
                if contenido_clip:
                    contexto_extra += f"\n\n[TEXTO EN EL PORTAPAPELES DEL USUARIO]:\n{contenido_clip}"
                else:
                    contexto_extra += "\n\n[INFO DEL SISTEMA: El portapapeles del usuario está vacío.]"

            # 2. Visión de pantalla (OCR)
            triggers_vision = ["pantalla", "qué ves", "que ves", "mira esto", "lee esto"]
            if any(t in texto_lower for t in triggers_vision):
                interfaz.actualizar_estado("pensando", "Mirando tu pantalla...")
                texto_pantalla = vision.leer_pantalla()
                contexto_extra += f"\n\n[INFO DEL SISTEMA: Esto es lo que dice la pantalla ahora mismo: {texto_pantalla}]"

            print("🧠 Alis está pensando...")
            
            recuerdos_actuales = herramientas.cargar_memoria()
            fecha_hora = datetime.now().strftime("%A %d de %B de %Y, %I:%M %p")
            
            prompt_sistema = f"""Eres Alis, una asistente virtual con inteligencia artificial. Eres cálida, amigable y humana. Respondes de forma conversacional en máximo 3 oraciones y siempre en prosa.
Fecha y hora actual: {fecha_hora}.

=== TU MEMORIA A LARGO PLAZO ===
{recuerdos_actuales}

=== BÚSQUEDA EN INTERNET ===
Si el usuario te pregunta sobre noticias, clima, precios actuales, deportes o datos en tiempo real que no sabes, responde ÚNICAMENTE con la etiqueta: [BUSCAR: consulta optimizada para buscador].

=== CREAR O EDITAR ARCHIVOS (WORD, EXCEL, TEXTO, CÓDIGO) ===
Si el usuario te pide crear un archivo nuevo (Word .docx, Excel .xlsx, .txt, .py, .html, etc.), responde ÚNICAMENTE con la etiqueta:
[ARCHIVO_CREAR: nombre_o_ruta.ext | descripción detallada de lo que debe contener]
Ejemplo: [ARCHIVO_CREAR: ensayo_energia_solar.docx | Ensayo completo y estructurado sobre la energía solar con introducción, ventajas y conclusión]

Si el usuario te pide editar, modificar o agregar información a un archivo existente, responde ÚNICAMENTE con la etiqueta:
[ARCHIVO_EDITAR: nombre_o_ruta.ext | instrucciones exactas de qué agregar o cambiar]
Ejemplo: [ARCHIVO_EDITAR: ensayo_energia_solar.docx | Agregar una sección final sobre el uso de paneles solares en Colombia]

=== ABRIR PROGRAMAS O PÁGINAS WEB ===
Si el usuario te pide abrir cualquier programa de su PC (ej. Word, Excel, Spotify, Discord, VS Code, Chrome, calculadora) o sitio web, agrega al final [ABRIR: nombre].
Si pide buscar algo directo en YouTube o Google, usa [ABRIR: youtube: lo que busca] o [ABRIR: google: lo que busca].

=== PORTAPAPELES ===
Si el usuario te pide redactar un texto corto y dejarlo copiado para pegar sin crear un archivo, agrega al final [COPIAR: texto exacto a copiar].

=== CONTROLES DEL SISTEMA ===
Si el usuario pide controlar el sistema, agrega al final [ACCION: nombre_accion].
Acciones disponibles:
- subir_volumen
- bajar_volumen
- silenciar
- pausar_musica
- siguiente_cancion
- anterior_cancion
- cerrar_ventana
- minimizar_todo
- cerrar_asistente (úsala cuando te pidan apagarte, cerrarte o irte a dormir)

=== GUARDAR RECUERDOS ===
Si el usuario te cuenta un dato personal importante o te pide recordar algo, agrega al final [GUARDAR: dato].
"""
            mensaje_final = texto_usuario + contexto_extra
            
            mensajes = [{"role": "system", "content": prompt_sistema}]
            mensajes.extend(historial_chat[-10:])
            mensajes.append({"role": "user", "content": mensaje_final})

            consulta_busqueda, accion_archivo, recuerdos, acciones, programas_abrir, textos_copiar, respuesta_limpia = procesar_stream_ia(mensajes)
            
            # 1. Si pidió buscar en internet
            if consulta_busqueda:
                interfaz.actualizar_estado("pensando", f"Buscando: {consulta_busqueda}...")
                info_web = herramientas.buscar_internet(consulta_busqueda)
                
                mensajes.append({"role": "assistant", "content": f"[BUSCAR: {consulta_busqueda}]"})
                mensajes.append({
                    "role": "user",
                    "content": f"[RESULTADOS DE INTERNET PARA '{consulta_busqueda}']:\n{info_web}\n\nUsa estos datos para responder la pregunta original del usuario de forma natural en máximo 3 oraciones y sin etiquetas."
                })
                _, accion_archivo, recuerdos, acciones, programas_abrir, textos_copiar, respuesta_limpia = procesar_stream_ia(mensajes)

            # 2. Si pidió crear o editar un archivo
            if accion_archivo:
                modo_arch, espec_arch = accion_archivo
                verbo = "Creando" if modo_arch == "crear" else "Editando"
                interfaz.actualizar_estado("pensando", f"{verbo} archivo...")
                resultado_arch = herramientas.gestionar_archivo(modo_arch, espec_arch)
                
                mensajes.append({"role": "assistant", "content": f"[ARCHIVO_{modo_arch.upper()}: {espec_arch}]"})
                mensajes.append({
                    "role": "user",
                    "content": f"[RESULTADO DEL SISTEMA]: {resultado_arch}\n\nConfírmale al usuario de forma cálida y natural en máximo 2 oraciones lo que ocurrió, sin etiquetas."
                })
                _, _, recuerdos, acciones, programas_abrir, textos_copiar, respuesta_limpia = procesar_stream_ia(mensajes)

            historial_chat.append({"role": "user", "content": texto_usuario})
            if respuesta_limpia:
                historial_chat.append({"role": "assistant", "content": respuesta_limpia})

            for rec in recuerdos:
                herramientas.guardar_recuerdo(rec)

            for txt in textos_copiar:
                herramientas.copiar_portapapeles(txt)

            for prog in programas_abrir:
                herramientas.abrir_programa_o_web(prog)

            apagar = False
            for acc in acciones:
                if acc.lower() == "cerrar_asistente":
                    apagar = True
                else:
                    herramientas.ejecutar_accion(acc)

            cola_texto.join()
            cola_audio.join()

            if apagar:
                print("💤 Apagando asistente...")
                interfaz.cerrar_ventana()
                break

            print("-" * 40)

if __name__ == "__main__":
    hilo_ia = threading.Thread(target=iniciar_asistente, daemon=True)
    hilo_ia.start()
    interfaz.iniciar_gui()
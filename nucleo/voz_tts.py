import os
import glob
import time
import queue
import tempfile
import threading
import asyncio
import edge_tts
import pygame
from config import VOZ_TTS
from interfaz import ventana

if not pygame.mixer.get_init():
    pygame.mixer.init()

cola_texto = queue.Queue()
cola_audio = queue.Queue()
_motores_iniciados = False


def _limpiar_temporales_antiguos():
    """Elimina audios MP3 huérfanos en %TEMP% de ejecuciones anteriores."""
    patron = os.path.join(tempfile.gettempdir(), "alicia_tts_*.mp3")
    for ruta in glob.glob(patron):
        try:
            os.remove(ruta)
        except Exception:
            pass


def detener_voz():
    """Detiene la reproducción actual de pygame al instante."""
    try:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.stop()
            pygame.mixer.music.unload()
    except Exception:
        pass


def vaciar_colas_voz():
    """Descarta frases y audios pendientes cuando el usuario presiona Detener."""
    while True:
        try:
            cola_texto.get_nowait()
            cola_texto.task_done()
        except queue.Empty:
            break

    while True:
        try:
            archivo_temp, _ = cola_audio.get_nowait()
            try:
                if archivo_temp and os.path.exists(archivo_temp):
                    os.remove(archivo_temp)
            except Exception:
                pass
            cola_audio.task_done()
        except queue.Empty:
            break

    detener_voz()


def _worker_sintesis():
    contador = 0
    dir_temp = tempfile.gettempdir()
    while True:
        frase, subtitulo = cola_texto.get()
        try:
            if ventana.debe_detener():
                continue

            contador += 1
            archivo_temp = os.path.join(dir_temp, f"alicia_tts_{os.getpid()}_{contador}.mp3")

            async def generar():
                comunicar = edge_tts.Communicate(frase, VOZ_TTS)
                await comunicar.save(archivo_temp)

            asyncio.run(generar())

            if ventana.debe_detener():
                if os.path.exists(archivo_temp):
                    os.remove(archivo_temp)
            else:
                cola_audio.put((archivo_temp, subtitulo))
        except Exception as e:
            print(f"⚠️ Error TTS: {e}")
        finally:
            cola_texto.task_done()


def _worker_reproductor():
    while True:
        archivo_temp, subtitulo = cola_audio.get()
        try:
            if ventana.debe_detener():
                continue

            ventana.actualizar_estado("hablando", subtitulo)
            pygame.mixer.music.load(archivo_temp)
            pygame.mixer.music.play()

            while pygame.mixer.music.get_busy():
                if ventana.debe_detener():
                    detener_voz()
                    break
                pygame.time.Clock().tick(20)

            try:
                pygame.mixer.music.unload()
            except Exception:
                pass
        except Exception as e:
            print(f"⚠️ Error audio: {e}")
        finally:
            try:
                if archivo_temp and os.path.exists(archivo_temp):
                    os.remove(archivo_temp)
            except Exception:
                pass
            cola_audio.task_done()


def iniciar_motores_voz():
    global _motores_iniciados
    if _motores_iniciados:
        return
    _motores_iniciados = True
    _limpiar_temporales_antiguos()
    threading.Thread(target=_worker_sintesis, daemon=True).start()
    threading.Thread(target=_worker_reproductor, daemon=True).start()


def encolar_frase(frase, subtitulo):
    if not frase or not frase.strip():
        return
    if ventana.debe_detener():
        return
    print(f"🌸 Alicia: {frase}")
    cola_texto.put((frase, subtitulo))


def esperar_fin_voz():
    """Espera a que se sinteticen y reproduzcan todas las frases en cola, o corta si se pulsa Detener."""
    while cola_texto.unfinished_tasks > 0 or cola_audio.unfinished_tasks > 0:
        if ventana.debe_detener():
            vaciar_colas_voz()
            return
        time.sleep(0.05)


def hablar_directo(texto):
    if not texto or not texto.strip():
        return
    encolar_frase(texto, texto)
    esperar_fin_voz()
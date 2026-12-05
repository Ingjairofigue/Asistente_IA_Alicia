import re
import time
from collections import deque
import numpy as np
import config

try:
    import sounddevice as sd
    USA_SOUNDDEVICE = True
except ImportError:
    import pyaudio
    USA_SOUNDDEVICE = False

SAMPLE_RATE = getattr(config, "SAMPLE_RATE", 16000)
CANALES = 1
CHUNK_MS = 30
CHUNK_SAMPLES = int(SAMPLE_RATE * CHUNK_MS / 1000)

PATRON_WAKE_WORD = re.compile(
    r"^(?:hola\s+|oye\s+|hey\s+)?(?:alicia|alisia|alisha|elicia|delicia)[\s,.:;!?¡¿-]*(.*)$",
    re.IGNORECASE,
)


def _obtener_ventana():
    try:
        from interfaz import ventana
        return ventana
    except ImportError:
        import ventana
        return ventana


class _FlujoMicrofono:
    """Abstrae la captura de audio a 16kHz mono int16 usando sounddevice o PyAudio."""

    def __init__(self, sample_rate=SAMPLE_RATE, chunk_samples=CHUNK_SAMPLES):
        self.sample_rate = sample_rate
        self.chunk_samples = chunk_samples
        self.stream = None
        self.pa = None

    def __enter__(self):
        if USA_SOUNDDEVICE:
            self.stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=CANALES,
                dtype="int16",
                blocksize=self.chunk_samples,
            )
            self.stream.start()
        else:
            self.pa = pyaudio.PyAudio()
            self.stream = self.pa.open(
                format=pyaudio.paInt16,
                channels=CANALES,
                rate=self.sample_rate,
                input=True,
                frames_per_buffer=self.chunk_samples,
            )
        return self

    def leer_chunk(self):
        if USA_SOUNDDEVICE:
            datos, _ = self.stream.read(self.chunk_samples)
            return datos.reshape(-1).astype(np.int16)
        raw = self.stream.read(self.chunk_samples, exception_on_overflow=False)
        return np.frombuffer(raw, dtype=np.int16)

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.stream:
            try:
                if USA_SOUNDDEVICE:
                    self.stream.stop()
                else:
                    self.stream.stop_stream()
                self.stream.close()
            except Exception:
                pass
        if self.pa:
            try:
                self.pa.terminate()
            except Exception:
                pass


def _calcular_rms(chunk_int16):
    if chunk_int16.size == 0:
        return 0.0
    datos = chunk_int16.astype(np.float32)
    return float(np.sqrt(np.mean(datos * datos)))


def _preparar_audio_memoria(chunks):
    """Normaliza el volumen en RAM y devuelve float32 [-1.0, 1.0] directo para faster-whisper."""
    audio_int16 = np.concatenate(chunks)
    if audio_int16.size == 0:
        return None

    audio_f = audio_int16.astype(np.float32)
    audio_f -= np.mean(audio_f)

    pico_actual = float(np.max(np.abs(audio_f)))
    if pico_actual >= 140.0:
        ganancia = min(24000.0 / pico_actual, 8.0)
        if ganancia > 1.05:
            audio_f = np.clip(audio_f * ganancia, -32767.0, 32767.0)

    return (audio_f / 32768.0).astype(np.float32)


def _calibrar_umbral(mic, segundos=0.25):
    num_chunks = max(6, int(segundos * 1000 / CHUNK_MS))
    niveles = [_calcular_rms(mic.leer_chunk()) for _ in range(num_chunks)]
    ruido_base = float(np.percentile(niveles, 55))
    return max(110.0, min(ruido_base * 2.0, 950.0))


def _esperar_fin_locucion(pausa_post_voz=0.35, max_espera=15.0):
    """Espera a que la cola de voz termine de sonar para no pisar la ventana ni grabar eco."""
    ventana = _obtener_ventana()
    inicio = time.time()
    silencio_continuo = 0.0

    while (time.time() - inicio) < max_espera:
        if hasattr(ventana, "debe_detener") and ventana.debe_detener():
            break
        ocupado = False
        try:
            import pygame
            if pygame.mixer.get_init() and (
                pygame.mixer.music.get_busy() or pygame.mixer.get_busy()
            ):
                ocupado = True
        except Exception:
            pass

        if ocupado:
            silencio_continuo = 0.0
        else:
            silencio_continuo += 0.03
            if silencio_continuo >= pausa_post_voz:
                break
        time.sleep(0.03)


def grabar_audio_usuario(timeout_inicio=8.0, pausa_fin=0.75, max_duracion=25.0):
    """Graba una orden del usuario tolerando pausas naturales al hablar."""
    ventana = _obtener_ventana()
    _esperar_fin_locucion(pausa_post_voz=0.35)

    if hasattr(ventana, "debe_detener") and ventana.debe_detener():
        return None

    ventana.actualizar_estado("escuchando", "Te sigo escuchando...")
    timeout_real = max(float(timeout_inicio or 7.5), 3.5)

    chunks_preroll = int(420 / CHUNK_MS)
    max_chunks_silencio_fin = int(pausa_fin * 1000 / CHUNK_MS)
    min_chunks_voz = int(240 / CHUNK_MS)

    with _FlujoMicrofono() as mic:
        umbral = _calibrar_umbral(mic, segundos=0.20)
        print(f"🎙️ [ESCUCHANDO]: Habla ahora... (umbral: {int(umbral)})", flush=True)

        preroll = deque(maxlen=chunks_preroll)
        grabacion = []

        hablando = False
        chunks_silencio = 0
        chunks_voz = 0
        inicio_espera = time.time()
        inicio_grabacion = None

        while True:
            if hasattr(ventana, "debe_detener") and ventana.debe_detener():
                return None

            chunk = mic.leer_chunk()
            rms = _calcular_rms(chunk)
            ventana.actualizar_volumen(rms)

            if not hablando:
                preroll.append(chunk)
                if rms >= umbral:
                    hablando = True
                    inicio_grabacion = time.time()
                    grabacion.extend(preroll)
                    chunks_voz = 1
                    chunks_silencio = 0
                elif (time.time() - inicio_espera) >= timeout_real:
                    ventana.actualizar_volumen(0.0)
                    return None
            else:
                grabacion.append(chunk)
                if rms >= umbral * 0.72:
                    chunks_voz += 1
                    chunks_silencio = 0
                else:
                    chunks_silencio += 1

                if chunks_silencio >= max_chunks_silencio_fin:
                    break
                if (time.time() - inicio_grabacion) >= max_duracion:
                    break

    ventana.actualizar_volumen(0.0)
    if chunks_voz < min_chunks_voz or not grabacion:
        return None

    return _preparar_audio_memoria(grabacion)


def esperar_wake_word(oido):
    """Escucha en segundo plano hasta detectar 'Alicia' (solo o con orden directa completa)."""
    ventana = _obtener_ventana()
    _esperar_fin_locucion(pausa_post_voz=0.35)
    ventana.actualizar_estado("esperando", "Di 'Alicia' cuando me necesites.")

    chunks_preroll = int(420 / CHUNK_MS)
    max_chunks_silencio = int(650 / CHUNK_MS)
    min_chunks_voz = int(210 / CHUNK_MS)
    max_chunks_frase = int(9500 / CHUNK_MS)

    prompt_wake = (
        "Alicia, hola Alicia, oye Alicia, Minecraft, puerto LAN, portapapeles, "
        "sígueme, ven acá, recolecta madera, tala madera, consigue carne, dame la madera, "
        "modo juego, modo directo, modo guardia, sal del mundo, git, carpeta, proyecto."
    )

    with _FlujoMicrofono() as mic:
        umbral = _calibrar_umbral(mic, segundos=0.22)
        print(f"\n🟢 Listo. Di 'Alicia' para despertarme... (umbral micro: {int(umbral)})", flush=True)

        preroll = deque(maxlen=chunks_preroll)
        buffer_frase = []
        hablando = False
        chunks_silencio = 0
        chunks_voz = 0

        while True:
            if hasattr(ventana, "debe_detener") and ventana.debe_detener():
                if hasattr(ventana, "limpiar_detencion"):
                    ventana.limpiar_detencion()

            chunk = mic.leer_chunk()
            rms = _calcular_rms(chunk)
            ventana.actualizar_volumen(rms)

            if not hablando:
                preroll.append(chunk)
                if rms < umbral:
                    umbral = max(110.0, min(950.0, umbral * 0.995 + (rms * 2.0) * 0.005))
                if rms >= umbral:
                    hablando = True
                    buffer_frase = list(preroll)
                    chunks_voz = 1
                    chunks_silencio = 0
            else:
                buffer_frase.append(chunk)
                if rms >= umbral * 0.72:
                    chunks_voz += 1
                    chunks_silencio = 0
                else:
                    chunks_silencio += 1

                if chunks_silencio >= max_chunks_silencio or len(buffer_frase) >= max_chunks_frase:
                    if chunks_voz >= min_chunks_voz:
                        audio_mem = _preparar_audio_memoria(buffer_frase)
                        texto = oido.transcribir(audio_mem, prompt_extra=prompt_wake, modo_rapido=False)
                        if texto:
                            print(f"👂 [OÍDO]: {texto}", flush=True)
                            coincidencia = PATRON_WAKE_WORD.match(texto.strip())
                            if coincidencia:
                                orden_restante = coincidencia.group(1).strip()
                                if len(orden_restante) >= 4:
                                    return "orden", orden_restante
                                return "wake", ""
                            elif "alicia" in texto.lower():
                                partes = re.split(
                                    r"\balicia\b[\s,.:;!?-]*", texto, maxsplit=1, flags=re.IGNORECASE
                                )
                                orden_restante = partes[1].strip() if len(partes) > 1 else ""
                                if len(orden_restante) >= 4:
                                    return "orden", orden_restante
                                return "wake", ""

                    hablando = False
                    buffer_frase = []
                    chunks_voz = 0
                    chunks_silencio = 0
                    preroll.clear()
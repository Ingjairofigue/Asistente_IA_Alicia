import os
import re
import tempfile
import numpy as np
from faster_whisper import WhisperModel
import config

# Diccionario de corrección fonética para términos técnicos y herramientas de Alicia
CORRECCIONES_TECNICAS = [
    (r"\b(?:hit|kit|jit)\s+(init|status|add|commit|push|pull|clone|branch|checkout|merge|log|diff|remote)\b", r"git \1"),
    (r"\brepositorio\s+(?:hit|kit|jit)\b", "repositorio git"),
    (r"\b(?:importa\s*papeles|porta\s*papeles)\b", "portapapeles"),
    (r"\b(?:roden|fronend|front\s+end)\b", "frontend"),
    (r"\b(?:bakend|baquen|back\s+end)\b", "backend"),
    (r"\b(?:paiton|payton)\b", "Python"),
    (r"\b(?:paitest|paytest|pai\s+test)\b", "pytest"),
    (r"\b(?:yason|jeison|jaison)\b", "JSON"),
    (r"\b(?:guitjab|git\s+hub|get\s+hub)\b", "GitHub"),
    (r"\b(?:play\s+right|play\s+wright|pleirait)\b", "Playwright"),
    (r"\b(?:context\s+siete|context\s+seven)\b", "Context7"),
    (r"\bsequential\s+thinking\b", "Sequential Thinking"),
    (r"\b(?:en\s+pi\s+em|ene\s+pe\s+eme)\b", "npm"),
    (r"\b(?:en\s+pi\s+ex|ene\s+pe\s+equis)\b", "npx"),
    (r"\b(?:punto\s+env|archivo\s+env)\b", ".env"),
    (r"\b(?:punto\s+gitignore|git\s+ignore)\b", ".gitignore"),
    (r"\blocal\s+host\b", "localhost"),
    (r"\b(?:riact|react)\b", "React"),
    (r"\b(?:doker|docker)\b", "Docker"),
    (r"\b(?:ese\s+cu\s+ele)\b", "SQL"),
    (r"\b(?:eme\s+ce\s+pe)\b", "MCP"),
]

ALUCINACIONES_WHISPER = (
    "subtítulos realizados por",
    "subtitulos realizados por",
    "gracias por ver el video",
    "suscríbete al canal",
    "amara.org",
    "mbc 뉴스",
)

PROMPT_TECNICO_BASE = (
    "Alicia, carpeta de trabajo, fijar carpeta, portapapeles, proyecto, "
    "git, git init, git status, git add, git commit, git push, GitHub, "
    "Python, pytest, FastAPI, Flask, Node, npm, npx, Express, Sequelize, "
    "React, TypeScript, JSON, .env, .gitignore, localhost, Docker, SQL, "
    "MCP, Context7, Sequential Thinking, Playwright, Render, Vercel."
)


def _normalizar_terminos_tecnicos(texto):
    resultado = texto.strip()
    for patron, reemplazo in CORRECCIONES_TECNICAS:
        resultado = re.sub(patron, reemplazo, resultado, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", resultado).strip()


class TranscriptorVoz:
    def __init__(self):
        # 'small' en int8 con todos los hilos CPU responde en ~0.5s manteniendo precisión técnica
        modelo = os.getenv("WHISPER_MODEL", getattr(config, "WHISPER_MODEL", "small"))
        dispositivo = os.getenv("WHISPER_DEVICE", getattr(config, "WHISPER_DEVICE", "cpu"))
        compute = os.getenv("WHISPER_COMPUTE_TYPE", getattr(config, "WHISPER_COMPUTE_TYPE", "int8"))
        hilos_cpu = max(4, os.cpu_count() or 4)

        print(f"Cargando faster-whisper ({modelo}, {compute}, {hilos_cpu} hilos)...")
        try:
            self.modelo = WhisperModel(
                modelo,
                device=dispositivo,
                compute_type=compute,
                cpu_threads=hilos_cpu,
            )
        except Exception as e:
            print(f"⚠️ No se pudo cargar '{modelo}' ({e}), usando 'base' como respaldo...")
            self.modelo = WhisperModel(
                "base",
                device=dispositivo,
                compute_type=compute,
                cpu_threads=hilos_cpu,
            )

    def transcribir(self, audio_input, prompt_extra=None, modo_rapido=False):
        """Acepta un arreglo NumPy float32 en memoria (ultra-rápido) o una ruta .wav."""
        if audio_input is None:
            return ""

        es_ruta = isinstance(audio_input, str)
        if es_ruta and not os.path.exists(audio_input):
            return ""
        if isinstance(audio_input, np.ndarray) and audio_input.size == 0:
            return ""

        prompt = prompt_extra or PROMPT_TECNICO_BASE
        try:
            segmentos, _ = self.modelo.transcribe(
                audio_input,
                language="es",
                beam_size=1,
                best_of=1,
                temperature=0.0,
                condition_on_previous_text=False,
                without_timestamps=True,
                initial_prompt=prompt,
                vad_filter=True,
                vad_parameters={
                    "threshold": 0.30,
                    "min_speech_duration_ms": 100,
                    "min_silence_duration_ms": 350,
                    "speech_pad_ms": 200,
                },
            )

            texto_bruto = " ".join(seg.text.strip() for seg in segmentos if seg.text).strip()
            if not texto_bruto:
                return ""

            texto_lower = texto_bruto.lower()
            if any(aluc in texto_lower for aluc in ALUCINACIONES_WHISPER):
                return ""

            return _normalizar_terminos_tecnicos(texto_bruto)

        except Exception as e:
            print(f"⚠️ [TRANSCRIPTOR]: Error transcribiendo audio: {e}")
            return ""
        finally:
            if es_ruta:
                try:
                    if os.path.dirname(os.path.abspath(audio_input)) == os.path.abspath(tempfile.gettempdir()):
                        os.remove(audio_input)
                except Exception:
                    pass
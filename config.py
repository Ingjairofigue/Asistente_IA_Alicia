import os
import glob
import httpx
from openai import OpenAI

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_VERBOSITY", "error")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _cargar_env_nativo():
    """Carga variables desde .env limpiando BOM y codificaciones de Windows."""
    ruta_env = os.path.join(BASE_DIR, ".env")
    if not os.path.exists(ruta_env):
        return
    with open(ruta_env, "rb") as f:
        crudo = f.read().replace(b"\x00", b"")
    texto = crudo.decode("utf-8-sig", errors="ignore")

    for linea in texto.splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        clave = clave.lstrip("\ufeff").strip().removeprefix("export ").strip()
        valor = valor.strip().strip('"').strip("'")
        if clave and valor:
            os.environ[clave] = valor


_cargar_env_nativo()

# --- RUTAS DEL SISTEMA ---
RUTA_USUARIO = os.path.expanduser("~")
RUTA_ESCRITORIO = os.path.join(RUTA_USUARIO, "Desktop")
RUTA_DOCUMENTOS = os.path.join(RUTA_USUARIO, "Documents")
RUTA_DESCARGAS = os.path.join(RUTA_USUARIO, "Downloads")


def _detectar_ruta_existente(patron, defecto):
    coincidencias = glob.glob(os.path.join(BASE_DIR, patron))
    return coincidencias[0] if coincidencias else os.path.join(BASE_DIR, defecto)


# --- MEMORIA Y APRENDIZAJE ---
ARCHIVO_MEMORIA = _detectar_ruta_existente("*memoria*.json", "memoria_alicia.json")
DB_MEMORIA = _detectar_ruta_existente("*memoria*db*", "db_memoria")
ARCHIVO_APRENDIZAJE = _detectar_ruta_existente("*aprendizaje*.json", "aprendizaje_alicia.json")
DB_APRENDIZAJE = _detectar_ruta_existente("*aprendizaje*db*", "db_aprendizaje")

# --- CREDENCIALES Y APIS ---
CLAVE_RESPALDO = ""

DEEPSEEK_API_KEY = (
    os.getenv("DEEPSEEK_API_KEY")
    or os.getenv("DEEPSEEK_KEY")
    or os.getenv("BRAIN_API_KEY")
    or os.getenv("API_KEY_DEEPSEEK")
    or os.getenv("API_KEY")
    or next((v for v in os.environ.values() if v.startswith(("sk-", "gsk_"))), "")
    or CLAVE_RESPALDO
)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
GEMINI_API_KEY = (
    os.getenv("GEMINI_API_KEY")
    or os.getenv("GEMINI_KEY")
    or next((v for v in os.environ.values() if v.startswith("AIza")), "")
)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "")

# --- CEREBRO PRINCIPAL (DeepSeek / OpenAI-compatible) ---
BRAIN_API_KEY = os.getenv("BRAIN_API_KEY") or DEEPSEEK_API_KEY or OPENAI_API_KEY
BRAIN_BASE_URL = os.getenv("BRAIN_BASE_URL", "https://api.deepseek.com/v1")
DEEPSEEK_KEY = BRAIN_API_KEY
DEEPSEEK_URL = BRAIN_BASE_URL
MODELO_IA = os.getenv("MODELO_IA", "deepseek-chat")
MODELO_RAZONADOR = os.getenv("MODELO_RAZONADOR", "deepseek-reasoner")

# --- CEREBRO LOCAL GRATUITO (Ollama para Modo Charla) ---
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

# --- VISIÓN DINÁMICA (Conectada automáticamente a GEMINI_KEY) ---
VISION_API_KEY = os.getenv("VISION_API_KEY") or GEMINI_API_KEY or OPENAI_API_KEY
VISION_BASE_URL = os.getenv("VISION_BASE_URL") or (
    "https://generativelanguage.googleapis.com/v1beta/openai/"
    if GEMINI_API_KEY and not os.getenv("VISION_API_KEY")
    else ""
)
MODELO_VISION = os.getenv("MODELO_VISION") or (
    "gemini-2.5-flash"
    if GEMINI_API_KEY and not os.getenv("MODELO_VISION")
    else ""
)

# --- CLIENTE HTTP PERSISTENTE (Pool de conexiones con Keep-Alive) ---
_BRAIN_CLIENT = None


def get_brain_client():
    global _BRAIN_CLIENT
    if _BRAIN_CLIENT is None:
        http_client = httpx.Client(
            timeout=httpx.Timeout(45.0, connect=10.0),
            limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
        )
        _BRAIN_CLIENT = OpenAI(
            api_key=BRAIN_API_KEY,
            base_url=BRAIN_BASE_URL,
            http_client=http_client,
            max_retries=1,
        )
    return _BRAIN_CLIENT


# --- AUDIO Y RECONOCIMIENTO DE VOZ ---
SAMPLE_RATE = 16000
TIEMPO_CONVERSACION_CONTINUA = float(os.getenv("TIEMPO_CONVERSACION_CONTINUA", "8.5"))
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")

# --- VOZ SINTÉTICA (edge-tts) ---
VOZ_TTS = os.getenv("VOZ_TTS", "es-MX-DaliaNeural")


def __getattr__(nombre):
    """Respaldo automático si algún módulo importa una constante adicional desde config."""
    if nombre.startswith("ARCHIVO_"):
        return _detectar_ruta_existente(f"*{nombre[8:].lower()}*.json", f"{nombre.lower()}.json")
    if nombre.startswith(("DB_", "CARPETA_", "RUTA_")):
        return os.path.join(BASE_DIR, nombre.lower())
    return os.getenv(nombre, "")
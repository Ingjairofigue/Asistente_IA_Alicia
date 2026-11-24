import os
import shutil
import urllib.request
from PIL import ImageGrab
import pytesseract

# Ruta del ejecutable de Tesseract en Windows
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Carpeta local para los idiomas
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CARPETA_TESSDATA = os.path.join(BASE_DIR, "tessdata")

# Le indicamos a Tesseract dónde buscar los idiomas usando la variable oficial
os.environ["TESSDATA_PREFIX"] = CARPETA_TESSDATA

def preparar_idiomas():
    os.makedirs(CARPETA_TESSDATA, exist_ok=True)
    ruta_spa = os.path.join(CARPETA_TESSDATA, "spa.traineddata")
    ruta_eng = os.path.join(CARPETA_TESSDATA, "eng.traineddata")
    
    eng_sistema = r'C:\Program Files\Tesseract-OCR\tessdata\eng.traineddata'
    if not os.path.exists(ruta_eng) and os.path.exists(eng_sistema):
        shutil.copy(eng_sistema, ruta_eng)
        
    if not os.path.exists(ruta_spa):
        print("📥 Descargando diccionario de español para los ojos de Alis...")
        url = "https://github.com/tesseract-ocr/tessdata_fast/raw/main/spa.traineddata"
        urllib.request.urlretrieve(url, ruta_spa)
        print("✅ Diccionario en español listo.")

preparar_idiomas()

def leer_pantalla():
    print("📸 Alis está mirando la pantalla...")
    captura = ImageGrab.grab()
    
    # Ya no necesitamos pasar 'config', usa TESSDATA_PREFIX automáticamente
    texto_extraido = pytesseract.image_to_string(captura, lang='spa+eng')
    texto_limpio = texto_extraido.strip()
    
    if not texto_limpio:
        return "No hay texto legible en la pantalla en este momento."
    
    return texto_limpio[:2000]
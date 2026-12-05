import sys
import os

if sys.stdout is None:
    sys.stdout = open(os.path.join(os.path.dirname(__file__), "alicia_inicio.log"), "w", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = sys.stdout

import os
import sys
import threading

os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
os.chdir(os.path.dirname(os.path.abspath(__file__)))

if sys.stdout is None:
    sys.stdout = open("alis.log", "w", encoding="utf-8", buffering=1)
if sys.stderr is None:
    sys.stderr = sys.stdout

from nucleo.cerebro import bucle_principal
from interfaz import ventana

if __name__ == "__main__":
    hilo_ia = threading.Thread(target=bucle_principal, daemon=True)
    hilo_ia.start()
    ventana.iniciar_gui()
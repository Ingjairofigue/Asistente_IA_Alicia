# -*- coding: utf-8 -*-
import os
ESCRITORIO = r'C:\Users\LENOVO\Desktop'
DOCUMENTOS = r'C:\Users\LENOVO\Documents'
DESCARGAS = r'C:\Users\LENOVO\Downloads'

import os, glob
for base in [r"C:\Users\LENOVO\OneDrive\Escritorio", r"C:\Users\LENOVO\Desktop"]:
    if os.path.isdir(base):
        for f in glob.glob(os.path.join(base, "**", "*"), recursive=True):
            n = os.path.basename(f).lower()
            if "exitos" in n and os.path.isfile(f):
                print(repr(f), round(os.path.getsize(f)/1024/1024,1), "MB")

import tkinter as tk
import math
import time
import ctypes
import os

# Variables compartidas (actualizadas desde el hilo de audio/IA)
estado_actual = "cargando"
subtitulo_actual = "Iniciando sistemas de Alis..."
volumen_actual = 0.0
debe_cerrar = False

# Colores por estado (RGB)
COLORES_ESTADO = {
    "cargando":   (148, 163, 184), # Gris azulado
    "esperando":  (56, 189, 248),  # Azul cielo (esperando 'Alexa')
    "escuchando": (16, 185, 129),  # Verde esmeralda (detectando tu voz)
    "pensando":   (168, 85, 247),  # Violeta (procesando / buscando)
    "hablando":   (244, 114, 182), # Rosa coral (Alis hablando)
}

ETIQUETAS_ESTADO = {
    "cargando":   "Cargando...",
    "esperando":  "Di 'Alexa' para hablar",
    "escuchando": "Te escucho...",
    "pensando":   "Pensando...",
    "hablando":   "Alis",
}

def actualizar_estado(nuevo_estado, texto=None):
    global estado_actual, subtitulo_actual
    estado_actual = nuevo_estado
    if texto is not None:
        subtitulo_actual = texto

def actualizar_volumen(volumen):
    global volumen_actual
    nivel = min(max((volumen - 60) / 300.0, 0.0), 1.0)
    volumen_actual = (volumen_actual * 0.55) + (nivel * 0.45)

def cerrar_ventana():
    global debe_cerrar
    debe_cerrar = True

def _mezclar_color(rgb_fg, rgb_bg, alfa):
    r = int(rgb_fg[0] * alfa + rgb_bg[0] * (1 - alfa))
    g = int(rgb_fg[1] * alfa + rgb_bg[1] * (1 - alfa))
    b = int(rgb_fg[2] * alfa + rgb_bg[2] * (1 - alfa))
    return f"#{r:02x}{g:02x}{b:02x}"

def iniciar_gui():
    root = tk.Tk()
    root.title("Alis IA")
    
    ANCHO, ALTO = 350, 175
    BG_RGB = (15, 23, 42)
    BG_HEX = "#0f172a"
    BORDE_HEX = "#1e293b"
    
    root.configure(bg=BORDE_HEX)
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    
    # Posicionar en la esquina inferior derecha
    pantalla_w = root.winfo_screenwidth()
    pantalla_h = root.winfo_screenheight()
    pos_x = pantalla_w - ANCHO - 20
    pos_y = pantalla_h - ALTO - 65
    root.geometry(f"{ANCHO}x{ALTO}+{pos_x}+{pos_y}")

    def hacer_visible_barra():
        try:
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            root.withdraw()
            root.after(10, root.deiconify)
        except Exception:
            pass

    root.after(50, hacer_visible_barra)

    marco = tk.Frame(root, bg=BG_HEX)
    marco.pack(fill="both", expand=True, padx=1, pady=1)

    # --- BARRA SUPERIOR ---
    barra = tk.Frame(marco, bg=BG_HEX, height=28)
    barra.pack(fill="x", padx=10, pady=(6, 0))

    lbl_titulo = tk.Label(
        barra, text="✦ ALIS", font=("Segoe UI", 9, "bold"),
        fg="#38bdf8", bg=BG_HEX
    )
    lbl_titulo.pack(side="left")

    lbl_estado = tk.Label(
        barra, text="• Cargando...", font=("Segoe UI", 9),
        fg="#94a3b8", bg=BG_HEX
    )
    lbl_estado.pack(side="left", padx=(8, 0))

    def cerrar_todo():
        root.destroy()
        os._exit(0)

    def minimizar():
        root.overrideredirect(False)
        root.iconify()

    def al_restaurar(event):
        if root.state() == "normal" and not root.overrideredirect():
            root.overrideredirect(True)
            hacer_visible_barra()

    root.bind("\x3cMap\x3e", al_restaurar)

    btn_cerrar = tk.Button(
        barra, text="✕", command=cerrar_todo,
        font=("Segoe UI", 9), fg="#64748b", bg=BG_HEX,
        activebackground="#ef4444", activeforeground="white",
        bd=0, cursor="hand2", padx=5
    )
    btn_cerrar.pack(side="right")

    btn_min = tk.Button(
        barra, text="—", command=minimizar,
        font=("Segoe UI", 9), fg="#64748b", bg=BG_HEX,
        activebackground="#334155", activeforeground="white",
        bd=0, cursor="hand2", padx=6
    )
    btn_min.pack(side="right")

    # Permitir arrastrar la ventana desde cualquier parte
    drag_data = {"x": 0, "y": 0}
    def iniciar_arrastre(event):
        drag_data["x"] = event.x
        drag_data["y"] = event.y

    def mover_ventana(event):
        x = root.winfo_x() + (event.x - drag_data["x"])
        y = root.winfo_y() + (event.y - drag_data["y"])
        root.geometry(f"+{x}+{y}")

    for widget in (marco, barra, lbl_titulo, lbl_estado):
        widget.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
        widget.bind("\x3cB1-Motion\x3e", mover_ventana)

    # --- CUERPO CENTRAL: ORBE ANIMADO + SUBTÍTULOS ---
    cuerpo = tk.Frame(marco, bg=BG_HEX)
    cuerpo.pack(fill="both", expand=True, padx=12, pady=(4, 10))

    canvas = tk.Canvas(
        cuerpo, width=90, height=90, bg=BG_HEX, highlightthickness=0
    )
    canvas.pack(side="left", pady=5)
    canvas.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
    canvas.bind("\x3cB1-Motion\x3e", mover_ventana)

    lbl_subtitulo = tk.Label(
        cuerpo, text=subtitulo_actual, font=("Segoe UI", 10 ),
        fg="#e2e8f0", bg=BG_HEX, wraplength=215, justify="left", anchor="w"
    )
    lbl_subtitulo.pack(side="left", fill="both", expand=True, padx=(10, 0))
    lbl_subtitulo.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
    lbl_subtitulo.bind("\x3cB1-Motion\x3e", mover_ventana)

    # Bucle de animación (33 FPS)
    def animar():
        if debe_cerrar:
            cerrar_todo()
            return

        t = time.time()
        rgb = COLORES_ESTADO.get(estado_actual, (56, 189, 248))
        etiqueta = ETIQUETAS_ESTADO.get(estado_actual, "")

        lbl_estado.config(text=f"• {etiqueta}", fg=_mezclar_color(rgb, BG_RGB, 0.9))
        lbl_titulo.config(fg=_mezclar_color(rgb, BG_RGB, 1.0))

        texto_mostrar = subtitulo_actual
        if len(texto_mostrar) > 135:
            texto_mostrar = texto_mostrar[:132] + "..."
        lbl_subtitulo.config(text=texto_mostrar)

        canvas.delete("all")
        cx, cy = 45, 45

        if estado_actual == "escuchando":
            pulso = volumen_actual * 18
        elif estado_actual == "hablando":
            pulso = abs(math.sin(t * 9)) * 10 + abs(math.cos(t * 5)) * 5
        elif estado_actual == "pensando":
            pulso = math.sin(t * 6) * 5
        else:
            pulso = math.sin(t * 2.5) * 3 + (volumen_actual * 8)

        # Halo exterior suave
        r_ext = 26 + pulso
        canvas.create_oval(
            cx - r_ext, cy - r_ext, cx + r_ext, cy + r_ext,
            fill=_mezclar_color(rgb, BG_RGB, 0.16), outline=""
        )

        # Anillo intermedio
        r_med = 19 + (pulso * 0.65)
        canvas.create_oval(
            cx - r_med, cy - r_med, cx + r_med, cy + r_med,
            fill=_mezclar_color(rgb, BG_RGB, 0.35),
            outline=_mezclar_color(rgb, BG_RGB, 0.75), width=1.5
        )

        # Núcleo brillante
        r_int = 11 + (pulso * 0.3)
        canvas.create_oval(
            cx - r_int, cy - r_int, cx + r_int, cy + r_int,
            fill=_mezclar_color(rgb, BG_RGB, 0.95), outline=""
        )

        # Punto orbital cuando está pensando
        if estado_actual == "pensando":
            angulo = t * 5
            ox = cx + math.cos(angulo) * 29
            oy = cy + math.sin(angulo) * 29
            canvas.create_oval(
                ox - 3.5, oy - 3.5, ox + 3.5, oy + 3.5,
                fill="#ffffff", outline=""
            )

        root.after(30, animar)

    animar()
    root.mainloop()
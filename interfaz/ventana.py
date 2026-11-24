import tkinter as tk
import math
import time
import ctypes
import os
import threading

# Variables compartidas (actualizadas desde el hilo de audio/IA)
estado_actual = "cargando"
subtitulo_actual = "Iniciando sistemas de Alicia..."
volumen_actual = 0.0
debe_cerrar = False

# Señal global para frenar voz y herramientas en cualquier hilo
EVENTO_DETENER = threading.Event()

# Paleta dinámica por estado (RGB)
COLORES_ESTADO = {
    "cargando":   (148, 163, 184),  # Slate plateado
    "esperando":  (56, 189, 248),   # Cyan eléctrico
    "escuchando": (16, 185, 129),   # Esmeralda neón
    "pensando":   (192, 132, 252),  # Violeta cuántico
    "hablando":   (244, 114, 182),  # Magenta coral
}

ETIQUETAS_ESTADO = {
    "cargando":   "INICIANDO",
    "esperando":  "EN ESPERA",
    "escuchando": "ESCUCHANDO",
    "pensando":   "PROCESANDO",
    "hablando":   "HABLANDO",
}


def actualizar_estado(nuevo_estado, texto=None):
    global estado_actual, subtitulo_actual
    estado_actual = nuevo_estado
    if texto is not None:
        subtitulo_actual = texto


def actualizar_volumen(volumen):
    global volumen_actual
    nivel = min(max((volumen - 45) / 260.0, 0.0), 1.0)
    volumen_actual = (volumen_actual * 0.45) + (nivel * 0.55)


def cerrar_ventana():
    global debe_cerrar
    debe_cerrar = True


def solicitar_detencion():
    """Activa el freno de emergencia y corta el audio al instante."""
    EVENTO_DETENER.set()
    try:
        import pygame
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.stop()
    except Exception:
        pass
    actualizar_estado("esperando", "🛑 Detenido. Di 'Alicia' cuando quieras.")


def limpiar_detencion():
    EVENTO_DETENER.clear()


def debe_detener():
    return EVENTO_DETENER.is_set()


def _mezclar_color(rgb_fg, rgb_bg, alfa):
    alfa = max(0.0, min(1.0, alfa))
    r = int(rgb_fg[0] * alfa + rgb_bg[0] * (1.0 - alfa))
    g = int(rgb_fg[1] * alfa + rgb_bg[1] * (1.0 - alfa))
    b = int(rgb_fg[2] * alfa + rgb_bg[2] * (1.0 - alfa))
    return f"#{r:02x}{g:02x}{b:02x}"


def iniciar_gui():
    root = tk.Tk()
    root.title("Alicia IA")

    ANCHO, ALTO = 380, 192
    BG_RGB = (9, 13, 22)
    BG_HEX = "#090d16"
    PANEL_HEX = "#111827"

    root.configure(bg="#1e293b")
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.96)
    except Exception:
        pass

    # Posicionar en la esquina inferior derecha
    pantalla_w = root.winfo_screenwidth()
    pantalla_h = root.winfo_screenheight()
    pos_x = pantalla_w - ANCHO - 22
    pos_y = pantalla_h - ALTO - 64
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

    # Marco exterior luminoso (cambia de color suavemente con el estado)
    borde_exterior = tk.Frame(root, bg="#1e293b")
    borde_exterior.pack(fill="both", expand=True)

    marco = tk.Frame(borde_exterior, bg=BG_HEX)
    marco.pack(fill="both", expand=True, padx=2, pady=2)

    # --- BARRA SUPERIOR HUD ---
    barra = tk.Frame(marco, bg=BG_HEX, height=30)
    barra.pack(side="top", fill="x", padx=12, pady=(8, 0))

    lbl_icono = tk.Label(
        barra, text="◈", font=("Segoe UI", 11, "bold"),
        fg="#38bdf8", bg=BG_HEX
    )
    lbl_icono.pack(side="left")

    lbl_titulo = tk.Label(
        barra, text="ALICIA", font=("Segoe UI", 9, "bold"),
        fg="#f8fafc", bg=BG_HEX
    )
    lbl_titulo.pack(side="left", padx=(5, 8))

    pill_estado = tk.Label(
        barra, text="INICIANDO", font=("Segoe UI", 7, "bold"),
        fg="#38bdf8", bg=PANEL_HEX, padx=8, pady=2
    )
    pill_estado.pack(side="left")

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
        bd=0, cursor="hand2", padx=6
    )
    btn_cerrar.pack(side="right")

    btn_min = tk.Button(
        barra, text="—", command=minimizar,
        font=("Segoe UI", 9), fg="#64748b", bg=BG_HEX,
        activebackground="#1e293b", activeforeground="white",
        bd=0, cursor="hand2", padx=6
    )
    btn_min.pack(side="right")

    # --- BARRA INFERIOR ---
    pie = tk.Frame(marco, bg=BG_HEX)
    pie.pack(side="bottom", fill="x", padx=12, pady=(2, 9))

    lbl_atajo = tk.Label(
        pie, text="MCP + Voz Activa  •  ESC para frenar",
        font=("Segoe UI", 8), fg="#475569", bg=BG_HEX
    )
    lbl_atajo.pack(side="left")

    btn_detener = tk.Button(
        pie,
        text="⏹ Detener",
        command=solicitar_detencion,
        bg="#991b1b",
        fg="#fecaca",
        activebackground="#dc2626",
        activeforeground="white",
        font=("Segoe UI", 9, "bold"),
        relief="flat",
        bd=0,
        padx=12,
        pady=3,
        cursor="hand2"
    )
    btn_detener.pack(side="right")

    btn_detener.bind("\x3cEnter\x3e", lambda _e: btn_detener.config(bg="#dc2626", fg="white"))
    btn_detener.bind("\x3cLeave\x3e", lambda _e: btn_detener.config(bg="#991b1b", fg="#fecaca"))
    root.bind("\x3cEscape\x3e", lambda _e: solicitar_detencion())

    # Arrastre fluido desde cualquier parte
    drag_data = {"x": 0, "y": 0}

    def iniciar_arrastre(event):
        drag_data["x"] = event.x
        drag_data["y"] = event.y

    def mover_ventana(event):
        x = root.winfo_x() + (event.x - drag_data["x"])
        y = root.winfo_y() + (event.y - drag_data["y"])
        root.geometry(f"+{x}+{y}")

    for widget in (marco, barra, pie, lbl_icono, lbl_titulo, pill_estado, lbl_atajo):
        widget.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
        widget.bind("\x3cB1-Motion\x3e", mover_ventana)

    # --- CUERPO CENTRAL: NÚCLEO ACÚSTICO + SUBTÍTULOS DINÁMICOS ---
    cuerpo = tk.Frame(marco, bg=BG_HEX)
    cuerpo.pack(fill="both", expand=True, padx=12, pady=(4, 2))

    canvas = tk.Canvas(
        cuerpo, width=102, height=102, bg=BG_HEX, highlightthickness=0
    )
    canvas.pack(side="left", pady=2)
    canvas.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
    canvas.bind("\x3cB1-Motion\x3e", mover_ventana)

    panel_texto = tk.Frame(cuerpo, bg=BG_HEX)
    panel_texto.pack(side="left", fill="both", expand=True, padx=(10, 0))

    lbl_subtitulo = tk.Label(
        panel_texto, text=subtitulo_actual, font=("Segoe UI", 10),
        fg="#e2e8f0", bg=BG_HEX, wraplength=235, justify="left", anchor="nw"
    )
    lbl_subtitulo.pack(side="top", fill="both", expand=True, pady=(4, 2))

    canvas_ondas = tk.Canvas(
        panel_texto, width=220, height=16, bg=BG_HEX, highlightthickness=0
    )
    canvas_ondas.pack(side="bottom", anchor="w", pady=(0, 2))

    for widget in (panel_texto, lbl_subtitulo, canvas_ondas):
        widget.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
        widget.bind("\x3cB1-Motion\x3e", mover_ventana)

    # Estado visual interpolado para transiciones suaves
    rgb_suave = [56.0, 189.0, 248.0]

    def animar():
        if debe_cerrar:
            cerrar_todo()
            return

        t = time.time()
        objetivo = COLORES_ESTADO.get(estado_actual, (56, 189, 248))
        for i in range(3):
            rgb_suave[i] += (objetivo[i] - rgb_suave[i]) * 0.16

        rgb = (int(rgb_suave[0]), int(rgb_suave[1]), int(rgb_suave[2]))
        etiqueta = ETIQUETAS_ESTADO.get(estado_actual, "ACTIVA")

        color_principal = _mezclar_color(rgb, BG_RGB, 1.0)
        color_borde = _mezclar_color(rgb, BG_RGB, 0.45)
        color_pill_bg = _mezclar_color(rgb, BG_RGB, 0.14)

        borde_exterior.config(bg=color_borde)
        lbl_icono.config(fg=color_principal)
        pill_estado.config(text=etiqueta, fg=color_principal, bg=color_pill_bg)

        texto_mostrar = subtitulo_actual
        if len(texto_mostrar) > 135:
            texto_mostrar = texto_mostrar[:132] + "..."
        lbl_subtitulo.config(text=texto_mostrar)

        # --- DIBUJO DEL NÚCLEO ACÚSTICO (102x102) ---
        canvas.delete("all")
        cx, cy = 51, 51

        if estado_actual == "escuchando":
            energia = 0.25 + volumen_actual * 0.95
            vel_rot = 1.8
        elif estado_actual == "hablando":
            energia = 0.45 + abs(math.sin(t * 8.5)) * 0.55
            vel_rot = 2.4
        elif estado_actual == "pensando":
            energia = 0.35 + math.sin(t * 5.0) * 0.20
            vel_rot = 4.6
        else:
            energia = 0.15 + math.sin(t * 2.2) * 0.08 + (volumen_actual * 0.45)
            vel_rot = 0.9

        # 1. Aura exterior difusa
        r_aura = 34 + energia * 10
        canvas.create_oval(
            cx - r_aura, cy - r_aura, cx + r_aura, cy + r_aura,
            fill=_mezclar_color(rgb, BG_RGB, 0.11), outline=""
        )

        # 2. Anillo orbital externo segmentado
        r_orb = 33 + energia * 4
        ang_base = (t * 65 * vel_rot) % 360
        for s in range(3):
            canvas.create_arc(
                cx - r_orb, cy - r_orb, cx + r_orb, cy + r_orb,
                start=ang_base + s * 120, extent=72, style="arc",
                outline=_mezclar_color(rgb, BG_RGB, 0.55), width=1.6
            )

        # 3. 16 rayos ecualizadores radiales
        num_rayos = 16
        r_base_rayo = 21 + energia * 2.5
        for k in range(num_rayos):
            ang = (2 * math.pi * k / num_rayos) - (t * 0.8)
            onda = abs(math.sin(t * 7.0 + k * 0.85))
            largo = 2.5 + onda * (10.5 * energia)
            x1 = cx + math.cos(ang) * r_base_rayo
            y1 = cy + math.sin(ang) * r_base_rayo
            x2 = cx + math.cos(ang) * (r_base_rayo + largo)
            y2 = cy + math.sin(ang) * (r_base_rayo + largo)
            canvas.create_line(
                x1, y1, x2, y2,
                fill=_mezclar_color(rgb, BG_RGB, 0.78), width=2, capstyle="round"
            )

        # 4. Anillo interior brillante
        r_med = 18 + energia * 3.5
        canvas.create_oval(
            cx - r_med, cy - r_med, cx + r_med, cy + r_med,
            fill=_mezclar_color(rgb, BG_RGB, 0.28),
            outline=color_principal, width=1.5
        )

        # 5. Núcleo central
        r_nuc = 10 + energia * 2.5
        canvas.create_oval(
            cx - r_nuc, cy - r_nuc, cx + r_nuc, cy + r_nuc,
            fill=color_principal, outline=""
        )

        # 6. Destello central blanco
        r_brillo = 3.5 + energia * 1.2
        canvas.create_oval(
            cx - r_brillo, cy - r_brillo, cx + r_brillo, cy + r_brillo,
            fill="#ffffff", outline=""
        )

        # --- MINI ESPECTRO DE ONDAS BAJO EL TEXTO ---
        canvas_ondas.delete("all")
        num_barras = 18
        for b in range(num_barras):
            bx = 3 + b * 11
            if estado_actual in ("escuchando", "hablando", "pensando"):
                fase = abs(math.sin(t * 9.5 + b * 0.65))
                alto_b = 3 + int(fase * 11 * min(1.2, energia + 0.2))
            else:
                alto_b = 2 + int(abs(math.sin(t * 2.5 + b * 0.4)) * 2)
            y_top = 14 - alto_b
            canvas_ondas.create_rectangle(
                bx, y_top, bx + 6, 14,
                fill=_mezclar_color(rgb, BG_RGB, 0.65), outline=""
            )

        root.after(28, animar)

    animar()
    root.mainloop()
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

# Paleta dinámica moderna por estado (RGB)
COLORES_ESTADO = {
    "cargando":   (148, 163, 184),  # Plata frío
    "esperando":  (56, 189, 248),   # Cyan cristal
    "escuchando": (16, 185, 129),   # Esmeralda vivo
    "pensando":   (168, 85, 247),   # Violeta neón
    "hablando":   (244, 114, 182),  # Magenta suave
}

ETIQUETAS_ESTADO = {
    "cargando":   "INICIANDO",
    "esperando":  "EN ESPERA",
    "escuchando": "ESCUCHANDO",
    "pensando":   "PENSANDO",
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
    volumen_actual = (volumen_actual * 0.42) + (nivel * 0.58)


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
    actualizar_estado("esperando", "Detenido. Di 'Alicia' cuando quieras.")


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


def _poligono_redondeado(canvas, x1, y1, x2, y2, r=20, **kwargs):
    """Dibuja un rectángulo suavizado con esquinas redondeadas reales en Tkinter Canvas."""
    puntos = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(puntos, smooth=True, **kwargs)


def iniciar_gui():
    root = tk.Tk()
    root.title("Alicia IA")

    ANCHO_FULL, ALTO_FULL = 416, 206
    ANCHO_MINI, ALTO_MINI = 264, 58

    KEY_TRANS = "#010203"
    BG_RGB = (11, 15, 25)
    BG_HEX = "#0b0f19"

    root.configure(bg=KEY_TRANS)
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.wm_attributes("-transparentcolor", KEY_TRANS)
        root.attributes("-alpha", 0.96)
    except Exception:
        pass

    pantalla_w = root.winfo_screenwidth()
    pantalla_h = root.winfo_screenheight()
    pos_x = pantalla_w - ANCHO_FULL - 24
    pos_y = pantalla_h - ALTO_FULL - 62
    root.geometry(f"{ANCHO_FULL}x{ALTO_FULL}+{pos_x}+{pos_y}")

    estado_ui = {"compacto": False}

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

    lienzo = tk.Canvas(
        root, width=ANCHO_FULL, height=ALTO_FULL,
        bg=KEY_TRANS, highlightthickness=0, bd=0
    )
    lienzo.pack(fill="both", expand=True)

    drag_data = {"x": 0, "y": 0}

    def iniciar_arrastre(event):
        drag_data["x"] = event.x_root - root.winfo_x()
        drag_data["y"] = event.y_root - root.winfo_y()

    def mover_ventana(event):
        x = event.x_root - drag_data["x"]
        y = event.y_root - drag_data["y"]
        root.geometry(f"+{x}+{y}")

    lienzo.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
    lienzo.bind("\x3cB1-Motion\x3e", mover_ventana)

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
    root.bind("\x3cEscape\x3e", lambda _e: solicitar_detencion())

    def alternar_compacto():
        estado_ui["compacto"] = not estado_ui["compacto"]
        cur_x = root.winfo_x()
        cur_y = root.winfo_y()
        if estado_ui["compacto"]:
            nuevo_x = cur_x + (ANCHO_FULL - ANCHO_MINI)
            nuevo_y = cur_y + (ALTO_FULL - ALTO_MINI)
            root.geometry(f"{ANCHO_MINI}x{ALTO_MINI}+{nuevo_x}+{nuevo_y}")
            lienzo.config(width=ANCHO_MINI, height=ALTO_MINI)
            btn_compacto.config(text="▴")
            lbl_subtitulo.place_forget()
            btn_detener.place_forget()
            btn_compacto.place(x=ANCHO_MINI - 76, y=15)
            btn_min.place(x=ANCHO_MINI - 52, y=15)
            btn_cerrar.place(x=ANCHO_MINI - 28, y=15)
        else:
            nuevo_x = max(10, cur_x - (ANCHO_FULL - ANCHO_MINI))
            nuevo_y = max(10, cur_y - (ALTO_FULL - ALTO_MINI))
            root.geometry(f"{ANCHO_FULL}x{ALTO_FULL}+{nuevo_x}+{nuevo_y}")
            lienzo.config(width=ANCHO_FULL, height=ALTO_FULL)
            btn_compacto.config(text="▾")
            lbl_subtitulo.place(x=134, y=54, width=262, height=96)
            btn_detener.place(x=ANCHO_FULL - 102, y=ALTO_FULL - 40)
            btn_compacto.place(x=ANCHO_FULL - 84, y=14)
            btn_min.place(x=ANCHO_FULL - 58, y=14)
            btn_cerrar.place(x=ANCHO_FULL - 32, y=14)

    btn_compacto = tk.Button(
        root, text="▾", command=alternar_compacto,
        font=("Segoe UI", 9, "bold"), fg="#94a3b8", bg=BG_HEX,
        activebackground="#1e293b", activeforeground="#f8fafc",
        bd=0, cursor="hand2", padx=4, pady=0
    )
    btn_compacto.place(x=ANCHO_FULL - 84, y=14)

    btn_min = tk.Button(
        root, text="—", command=minimizar,
        font=("Segoe UI", 8, "bold"), fg="#64748b", bg=BG_HEX,
        activebackground="#1e293b", activeforeground="#f8fafc",
        bd=0, cursor="hand2", padx=4, pady=0
    )
    btn_min.place(x=ANCHO_FULL - 58, y=14)

    btn_cerrar = tk.Button(
        root, text="✕", command=cerrar_todo,
        font=("Segoe UI", 8, "bold"), fg="#64748b", bg=BG_HEX,
        activebackground="#ef4444", activeforeground="white",
        bd=0, cursor="hand2", padx=4, pady=0
    )
    btn_cerrar.place(x=ANCHO_FULL - 32, y=14)

    lbl_subtitulo = tk.Label(
        root,
        text=subtitulo_actual,
        font=("Segoe UI", 10),
        fg="#e2e8f0",
        bg=BG_HEX,
        wraplength=256,
        justify="left",
        anchor="nw",
    )
    lbl_subtitulo.place(x=134, y=54, width=262, height=96)
    lbl_subtitulo.bind("\x3cButtonPress-1\x3e", iniciar_arrastre)
    lbl_subtitulo.bind("\x3cB1-Motion\x3e", mover_ventana)

    btn_detener = tk.Button(
        root,
        text="⏹ Detener",
        command=solicitar_detencion,
        bg="#7f1d1d",
        fg="#fecaca",
        activebackground="#dc2626",
        activeforeground="white",
        font=("Segoe UI", 8, "bold"),
        relief="flat",
        bd=0,
        padx=10,
        pady=3,
        cursor="hand2",
    )
    btn_detener.place(x=ANCHO_FULL - 102, y=ALTO_FULL - 40)
    btn_detener.bind("\x3cEnter\x3e", lambda _e: btn_detener.config(bg="#dc2626", fg="white"))
    btn_detener.bind("\x3cLeave\x3e", lambda _e: btn_detener.config(bg="#7f1d1d", fg="#fecaca"))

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
        color_borde = _mezclar_color(rgb, BG_RGB, 0.52)
        color_sutil = _mezclar_color(rgb, BG_RGB, 0.16)

        if estado_actual == "escuchando":
            energia = 0.28 + volumen_actual * 0.95
            vel_rot = 1.9
        elif estado_actual == "hablando":
            energia = 0.45 + abs(math.sin(t * 8.5)) * 0.55
            vel_rot = 2.5
        elif estado_actual == "pensando":
            energia = 0.36 + math.sin(t * 5.2) * 0.22
            vel_rot = 4.8
        else:
            energia = 0.14 + math.sin(t * 2.2) * 0.07 + (volumen_actual * 0.40)
            vel_rot = 0.9

        lienzo.delete("all")

        if estado_ui["compacto"]:
            w, h = ANCHO_MINI, ALTO_MINI
            _poligono_redondeado(lienzo, 2, 2, w - 2, h - 2, r=24, fill=BG_HEX, outline=color_borde, width=1.6)

            cx, cy = 28, h // 2
            r_aura = 13 + energia * 4
            lienzo.create_oval(cx - r_aura, cy - r_aura, cx + r_aura, cy + r_aura, fill=color_sutil, outline="")
            r_nuc = 7 + energia * 2
            lienzo.create_oval(cx - r_nuc, cy - r_nuc, cx + r_nuc, cy + r_nuc, fill=color_principal, outline="")
            lienzo.create_oval(cx - 2.5, cy - 2.5, cx + 2.5, cy + 2.5, fill="#ffffff", outline="")

            lienzo.create_text(
                50, 21, text="ALICIA", anchor="w",
                font=("Segoe UI", 9, "bold"), fill="#f8fafc"
            )
            lienzo.create_text(
                50, 38, text=etiqueta, anchor="w",
                font=("Segoe UI", 7, "bold"), fill=color_principal
            )
        else:
            w, h = ANCHO_FULL, ALTO_FULL
            _poligono_redondeado(lienzo, 2, 2, w - 2, h - 2, r=24, fill=BG_HEX, outline=color_borde, width=1.6)

            cx, cy = 68, 102
            r_glow = 46 + energia * 12
            lienzo.create_oval(
                cx - r_glow, cy - r_glow, cx + r_glow, cy + r_glow,
                fill=_mezclar_color(rgb, BG_RGB, 0.09), outline=""
            )

            lienzo.create_line(20, 44, w - 20, 44, fill="#1e293b", width=1)

            lienzo.create_text(
                22, 23, text="◈", anchor="w",
                font=("Segoe UI", 11, "bold"), fill=color_principal
            )
            lienzo.create_text(
                40, 23, text="ALICIA", anchor="w",
                font=("Segoe UI", 9, "bold"), fill="#f8fafc"
            )

            _poligono_redondeado(lienzo, 96, 13, 184, 33, r=10, fill=color_sutil, outline="")
            lienzo.create_text(
                140, 23, text=etiqueta, anchor="center",
                font=("Segoe UI", 7, "bold"), fill=color_principal
            )

            r_orb1 = 41 + energia * 4
            ang1 = (t * 60 * vel_rot) % 360
            for s in range(3):
                lienzo.create_arc(
                    cx - r_orb1, cy - r_orb1, cx + r_orb1, cy + r_orb1,
                    start=ang1 + s * 120, extent=68, style="arc",
                    outline=_mezclar_color(rgb, BG_RGB, 0.55), width=1.5
                )

            r_orb2 = 34 + energia * 3
            ang2 = (-t * 45 * vel_rot) % 360
            for s in range(2):
                lienzo.create_arc(
                    cx - r_orb2, cy - r_orb2, cx + r_orb2, cy + r_orb2,
                    start=ang2 + s * 180, extent=95, style="arc",
                    outline=_mezclar_color(rgb, BG_RGB, 0.35), width=1.2
                )

            num_rayos = 20
            r_base = 23 + energia * 2.5
            for k in range(num_rayos):
                ang = (2 * math.pi * k / num_rayos) - (t * 0.7)
                onda = abs(math.sin(t * 7.2 + k * 0.8))
                largo = 2.0 + onda * (11.0 * energia)
                x1 = cx + math.cos(ang) * r_base
                y1 = cy + math.sin(ang) * r_base
                x2 = cx + math.cos(ang) * (r_base + largo)
                y2 = cy + math.sin(ang) * (r_base + largo)
                lienzo.create_line(
                    x1, y1, x2, y2,
                    fill=_mezclar_color(rgb, BG_RGB, 0.82), width=2, capstyle="round"
                )

            r_med = 19 + energia * 3.5
            lienzo.create_oval(
                cx - r_med, cy - r_med, cx + r_med, cy + r_med,
                fill=_mezclar_color(rgb, BG_RGB, 0.28),
                outline=color_principal, width=1.5
            )
            r_nuc = 11 + energia * 2.5
            lienzo.create_oval(
                cx - r_nuc, cy - r_nuc, cx + r_nuc, cy + r_nuc,
                fill=color_principal, outline=""
            )
            r_brillo = 3.8 + energia * 1.2
            lienzo.create_oval(
                cx - r_brillo, cy - r_brillo, cx + r_brillo, cy + r_brillo,
                fill="#ffffff", outline=""
            )

            for b in range(16):
                bx = 136 + b * 10
                if estado_actual in ("escuchando", "hablando", "pensando"):
                    fase = abs(math.sin(t * 9.5 + b * 0.65))
                    alto_b = 3 + int(fase * 11 * min(1.2, energia + 0.2))
                else:
                    alto_b = 2 + int(abs(math.sin(t * 2.5 + b * 0.4)) * 2)
                y_bot = h - 22
                y_top = y_bot - alto_b
                lienzo.create_rectangle(
                    bx, y_top, bx + 5, y_bot,
                    fill=_mezclar_color(rgb, BG_RGB, 0.68), outline=""
                )

            texto_mostrar = subtitulo_actual
            if len(texto_mostrar) > 155:
                texto_mostrar = texto_mostrar[:152] + "..."
            lbl_subtitulo.config(text=texto_mostrar)

        root.after(28, animar)

    animar()
    root.mainloop()
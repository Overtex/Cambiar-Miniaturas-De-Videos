import tkinter as tk
from tkinter import filedialog, messagebox
import subprocess
import os
import shutil
import time
import ctypes
import tempfile
import threading

# Auto-instala Pillow si no está
try:
    from PIL import Image, ImageTk, ImageDraw, ImageFont
except ImportError:
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "Pillow"])
    from PIL import Image, ImageTk, ImageDraw, ImageFont

# ── Rutas ffmpeg ───────────────────────────────────────────────────────────────
BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
FFMPEG_PATH = os.path.join(BASE_DIR, "ffmpeg.exe")

THUMB_W, THUMB_H = 270, 168
FRAME_W, FRAME_H = 560, 315   # preview grande en selector de frame

# ── Paleta ─────────────────────────────────────────────────────────────────────
BG       = "#0f0f13"
PANEL    = "#1a1a22"
BORDER   = "#2a2a38"
ACCENT   = "#e05c00"
ACCENT2  = "#ff8c42"
TEXT     = "#f0ede8"
SUBTEXT  = "#888899"
DARK_BOX = "#14141c"

# ══════════════════════════════════════════════════════════════════════════════
# Helpers ffmpeg
# ══════════════════════════════════════════════════════════════════════════════

def get_video_duration(video_path):
    try:
        r = subprocess.run([FFMPEG_PATH, "-i", video_path],
                           capture_output=True, text=True,
                           creationflags=0x08000000, timeout=10)
        for line in r.stderr.splitlines():
            if "Duration:" in line:
                part = line.split("Duration:")[1].split(",")[0].strip()
                h, m, s = part.split(":")
                return float(h)*3600 + float(m)*60 + float(s)
    except Exception:
        pass
    return None


def extraer_frame_en(video_path, segundo):
    try:
        tmp = tempfile.mktemp(suffix=".jpg")
        cmd = [FFMPEG_PATH, "-y", "-ss", str(segundo), "-i", video_path,
               "-vframes", "1", "-q:v", "2", tmp]
        r = subprocess.run(cmd, capture_output=True,
                           creationflags=0x08000000, timeout=15)
        if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 200:
            img = Image.open(tmp).copy()
            os.remove(tmp)
            return img
        if os.path.exists(tmp):
            try: os.remove(tmp)
            except: pass
    except Exception:
        pass
    return None


def es_frame_oscuro(img, umbral=18):
    try:
        small = img.resize((32, 32)).convert("L")
        return sum(small.getdata()) / (32*32) < umbral
    except Exception:
        return False


def detectar_streams_video(video_path):
    streams = []
    try:
        r = subprocess.run([FFMPEG_PATH, "-i", video_path],
                           capture_output=True, text=True,
                           creationflags=0x08000000, timeout=10)
        idx = 0
        for line in r.stderr.splitlines():
            ls = line.strip()
            if "Stream #0:" in ls and "Video:" in ls:
                streams.append({"stream_idx": idx,
                                 "attached_pic": "attached pic" in ls.lower()})
                idx += 1
    except Exception:
        pass
    return streams


def extraer_miniatura_video(video_path):
    streams = sorted(detectar_streams_video(video_path),
                     key=lambda s: 0 if s["attached_pic"] else 1)
    for s in streams:
        try:
            tmp = tempfile.mktemp(suffix=".jpg")
            cmd = [FFMPEG_PATH, "-y", "-i", video_path,
                   "-map", f"0:v:{s['stream_idx']}", "-vframes", "1",
                   "-f", "image2", tmp]
            r = subprocess.run(cmd, capture_output=True,
                               creationflags=0x08000000, timeout=10)
            if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 200:
                img = Image.open(tmp).copy()
                os.remove(tmp)
                if not es_frame_oscuro(img):
                    return img
            if os.path.exists(tmp):
                try: os.remove(tmp)
                except: pass
        except Exception:
            pass

    dur = get_video_duration(video_path) or 120
    for p in (0.10, 0.20, 0.30, 0.15, 0.40, 0.50, 0.05):
        img = extraer_frame_en(video_path, dur * p)
        if img and not es_frame_oscuro(img):
            return img
    for p in (0.10, 0.20, 0.30):
        img = extraer_frame_en(video_path, dur * p)
        if img:
            return img
    return None


def refrescar_cache_windows(ruta):
    try:
        shell32 = ctypes.windll.shell32
        shell32.SHChangeNotify(0x00002000, 0x0005, ctypes.c_wchar_p(ruta), None)
        shell32.SHChangeNotify(0x00002000, 0x0005,
                               ctypes.c_wchar_p(os.path.dirname(ruta)), None)
        td = os.path.join(os.environ.get("LOCALAPPDATA",""),
                          "Microsoft","Windows","Explorer")
        if os.path.isdir(td):
            for f in os.listdir(td):
                if f.startswith("thumbcache") and f.endswith(".db"):
                    try: os.remove(os.path.join(td, f))
                    except: pass
        shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception as e:
        print(f"Cache warning: {e}")


# ══════════════════════════════════════════════════════════════════════════════
# Helpers UI
# ══════════════════════════════════════════════════════════════════════════════

def fit_image(pil_img, w, h):
    pil_img.thumbnail((w, h), Image.LANCZOS)
    canvas = Image.new("RGB", (w, h), (20, 20, 28))
    canvas.paste(pil_img, ((w - pil_img.width)//2, (h - pil_img.height)//2))
    return canvas


def make_placeholder(w, h, msg="sin imagen"):
    img  = Image.new("RGB", (w, h), (20, 20, 30))
    draw = ImageDraw.Draw(img)
    cx, cy = w//2, h//2
    draw.rectangle([cx-36, cy-20, cx+36, cy+20], outline=(50,50,70), width=1)
    draw.line([cx-10, cy, cx+10, cy], fill=(50,50,70), width=1)
    draw.line([cx, cy-10, cx, cy+10], fill=(50,50,70), width=1)
    draw.text((cx, cy+32), msg, fill=(55,55,75), anchor="mm")
    return ImageTk.PhotoImage(img)


def fmt_tiempo(seg):
    seg = int(seg)
    h = seg // 3600
    m = (seg % 3600) // 60
    s = seg % 60
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


# ══════════════════════════════════════════════════════════════════════════════
# Ventana selector de frame
# ══════════════════════════════════════════════════════════════════════════════

class FramePickerWindow(tk.Toplevel):
    """
    Ventana secundaria para elegir un frame del video como miniatura.
    - Slider de tiempo
    - Preview grande del frame
    - Entrada manual de tiempo HH:MM:SS
    - Botón "Usar este frame"
    """
    def __init__(self, parent, video_path, duracion, on_select):
        super().__init__(parent)
        self.title("Seleccionar frame del video")
        self.configure(bg=BG)
        self.resizable(False, False)
        self.grab_set()   # modal

        self.video_path = video_path
        self.duracion   = duracion
        self.on_select  = on_select   # callback(PIL.Image)
        self._frame_pil = None        # frame actual
        self._load_job  = None        # after() job pendiente

        self._build()
        # Carga frame inicial al 10%
        self._seek(duracion * 0.10)

    def _build(self):
        # ── Título ──
        tk.Label(self, text="SELECCIONAR FRAME", bg=BG, fg=ACCENT,
                 font=("Georgia", 14, "bold")).pack(pady=(16, 2))
        tk.Label(self, text="Mueve el slider o escribe el tiempo exacto",
                 bg=BG, fg=SUBTEXT, font=("Consolas", 9)).pack()
        tk.Frame(self, bg=ACCENT, height=2).pack(fill="x", padx=20, pady=(8,12))

        # ── Preview grande ──
        self.preview = tk.Label(self, bg=DARK_BOX,
                                width=FRAME_W, height=FRAME_H)
        self.preview.pack(padx=20)
        ph = make_placeholder(FRAME_W, FRAME_H, "cargando…")
        self.preview.configure(image=ph)
        self.preview._ph = ph

        # ── Tiempo actual ──
        self.lbl_tiempo = tk.Label(self, text="00:00", bg=BG, fg=ACCENT2,
                                   font=("Consolas", 13, "bold"))
        self.lbl_tiempo.pack(pady=(10, 2))

        # ── Slider ──
        slider_frame = tk.Frame(self, bg=BG)
        slider_frame.pack(fill="x", padx=20, pady=(0, 4))
        tk.Label(slider_frame, text="0:00", bg=BG, fg=SUBTEXT,
                 font=("Consolas", 8)).pack(side="left")
        self.slider = tk.Scale(
            slider_frame, from_=0, to=self.duracion,
            orient="horizontal", bg=BG, fg=TEXT,
            troughcolor=BORDER, highlightthickness=0,
            activebackground=ACCENT, sliderrelief="flat",
            showvalue=False, resolution=0.5,
            command=self._on_slider
        )
        self.slider.pack(side="left", fill="x", expand=True, padx=8)
        tk.Label(slider_frame, text=fmt_tiempo(self.duracion),
                 bg=BG, fg=SUBTEXT, font=("Consolas", 8)).pack(side="left")

        # ── Entrada manual ──
        manual_frame = tk.Frame(self, bg=BG)
        manual_frame.pack(pady=(2, 12))

        tk.Label(manual_frame, text="Ir a tiempo:", bg=BG, fg=SUBTEXT,
                 font=("Consolas", 9)).pack(side="left", padx=(0,6))
        self.entry_tiempo = tk.Entry(
            manual_frame, width=10, bg=PANEL, fg=TEXT,
            insertbackground=TEXT, relief="flat",
            highlightbackground=BORDER, highlightthickness=1,
            font=("Consolas", 11), justify="center"
        )
        self.entry_tiempo.insert(0, "00:00")
        self.entry_tiempo.pack(side="left", padx=(0,6))
        self.entry_tiempo.bind("<Return>", self._on_entry)

        tk.Button(manual_frame, text="Ir", bg=BORDER, fg=TEXT,
                  activebackground=ACCENT, relief="flat",
                  font=("Consolas", 9), cursor="hand2", padx=10,
                  command=self._on_entry).pack(side="left")

        # ── Botones ──
        btn_row = tk.Frame(self, bg=BG)
        btn_row.pack(pady=(0, 16))

        tk.Button(btn_row, text="Cancelar", bg=BORDER, fg=TEXT,
                  activebackground="#3a3a50", relief="flat",
                  font=("Consolas", 9), cursor="hand2", padx=16, pady=8,
                  command=self.destroy).pack(side="left", padx=(0,10))

        self.btn_usar = tk.Button(
            btn_row, text="✔  Usar este frame",
            bg=ACCENT, fg="white", activebackground=ACCENT2,
            font=("Georgia", 10, "bold"), relief="flat",
            cursor="hand2", padx=20, pady=8,
            command=self._confirmar
        )
        self.btn_usar.pack(side="left")

        # ── Status carga ──
        self.lbl_status = tk.Label(self, text="", bg=BG, fg=SUBTEXT,
                                   font=("Consolas", 8))
        self.lbl_status.pack()

    # ── Lógica ────────────────────────────────────────────────────────────────

    def _on_slider(self, val):
        """Cuando el usuario mueve el slider, espera 300 ms antes de cargar."""
        seg = float(val)
        self.lbl_tiempo.configure(text=fmt_tiempo(seg))
        self.entry_tiempo.delete(0, tk.END)
        self.entry_tiempo.insert(0, fmt_tiempo(seg))
        # Debounce: cancela carga anterior si el slider sigue moviéndose
        if self._load_job:
            self.after_cancel(self._load_job)
        self._load_job = self.after(300, lambda: self._seek(seg))

    def _on_entry(self, event=None):
        """Interpreta el texto de la entrada y salta a ese segundo."""
        txt = self.entry_tiempo.get().strip()
        try:
            partes = txt.split(":")
            if len(partes) == 3:
                seg = int(partes[0])*3600 + int(partes[1])*60 + float(partes[2])
            elif len(partes) == 2:
                seg = int(partes[0])*60 + float(partes[1])
            else:
                seg = float(partes[0])
            seg = max(0, min(seg, self.duracion))
            self.slider.set(seg)
            self._seek(seg)
        except Exception:
            self.lbl_status.configure(text="Formato inválido. Usa MM:SS o HH:MM:SS")

    def _seek(self, segundo):
        """Extrae el frame en un hilo para no congelar la UI."""
        self.lbl_status.configure(text="Cargando frame…")
        self.btn_usar.configure(state="disabled")

        def worker():
            img = extraer_frame_en(self.video_path, segundo)
            self.after(0, lambda: self._mostrar_frame(img))

        threading.Thread(target=worker, daemon=True).start()

    def _mostrar_frame(self, img):
        if img:
            self._frame_pil = img
            photo = ImageTk.PhotoImage(fit_image(img.copy(), FRAME_W, FRAME_H))
            self.preview.configure(image=photo)
            self.preview._photo = photo
            self.lbl_status.configure(text="")
        else:
            ph = make_placeholder(FRAME_W, FRAME_H, "error al cargar frame")
            self.preview.configure(image=ph)
            self.preview._ph = ph
            self._frame_pil = None
            self.lbl_status.configure(text="No se pudo cargar el frame.")
        self.btn_usar.configure(state="normal")

    def _confirmar(self):
        if self._frame_pil:
            self.on_select(self._frame_pil.copy())
        self.destroy()


# ══════════════════════════════════════════════════════════════════════════════
# App principal
# ══════════════════════════════════════════════════════════════════════════════

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Thumbnail Replacer")
        self.geometry("700x600")
        self.resizable(False, False)
        self.configure(bg=BG)

        self.video_path  = tk.StringVar()
        self.image_path  = tk.StringVar()
        self._ref_orig   = None
        self._ref_new    = None
        self._duracion   = None   # duración del video cargado
        self._frame_tmp  = None   # PIL.Image del frame elegido (si modo frame)

        self._build_ui()

    # ── UI ─────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        # Título
        hdr = tk.Frame(self, bg=BG)
        hdr.pack(fill="x", padx=28, pady=(20, 2))
        tk.Label(hdr, text="THUMBNAIL", bg=BG, fg=ACCENT,
                 font=("Georgia", 20, "bold")).pack(side="left")
        tk.Label(hdr, text=" REPLACER", bg=BG, fg=TEXT,
                 font=("Georgia", 20, "bold")).pack(side="left")

        tk.Label(self, text="Previsualiza y reemplaza la miniatura de tu video MP4",
                 bg=BG, fg=SUBTEXT, font=("Consolas", 9)).pack(anchor="w", padx=30)
        tk.Frame(self, bg=ACCENT, height=2).pack(fill="x", padx=28, pady=(8, 16))

        # ── Previews ──
        preview_row = tk.Frame(self, bg=BG)
        preview_row.pack(padx=28)

        self.lbl_orig, _ = self._thumb_panel(preview_row, "MINIATURA ACTUAL",  "left")
        tk.Label(preview_row, text="→", bg=BG, fg=ACCENT,
                 font=("Georgia", 26, "bold")).pack(side="left", padx=12)
        self.lbl_new,  _ = self._thumb_panel(preview_row, "NUEVA MINIATURA", "left")

        ph  = make_placeholder(THUMB_W, THUMB_H)
        ph2 = make_placeholder(THUMB_W, THUMB_H)
        self.lbl_orig.configure(image=ph);  self.lbl_orig._ph = ph
        self.lbl_new.configure(image=ph2);  self.lbl_new._ph  = ph2

        # ── Fila video ──
        file_frame = tk.Frame(self, bg=BG)
        file_frame.pack(padx=28, fill="x", pady=(16, 0))
        file_frame.columnconfigure(1, weight=1)
        self._file_row(file_frame, "📁  Video MP4:",
                       self.video_path, self._pick_video, row=0)

        # ── Separador fuente de miniatura ──
        sep = tk.Frame(self, bg=BG)
        sep.pack(padx=28, fill="x", pady=(14, 0))
        tk.Label(sep, text="FUENTE DE LA NUEVA MINIATURA",
                 bg=BG, fg=SUBTEXT, font=("Consolas", 8, "bold")).pack(anchor="w")
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=28, pady=(4,10))

        # ── Dos opciones: imagen externa / frame del video ──
        self.modo = tk.StringVar(value="imagen")

        opts = tk.Frame(self, bg=BG)
        opts.pack(padx=28, fill="x")

        # Opción A: imagen externa
        col_a = tk.Frame(opts, bg=BG)
        col_a.pack(side="left", fill="x", expand=True)
        tk.Radiobutton(col_a, text="🖼️  Imagen externa (JPG/PNG)",
                       variable=self.modo, value="imagen",
                       bg=BG, fg=TEXT, selectcolor=PANEL,
                       activebackground=BG, font=("Consolas", 9),
                       command=self._actualizar_modo).pack(anchor="w")

        img_row = tk.Frame(col_a, bg=BG)
        img_row.pack(fill="x", pady=(4,0))
        self.entry_img = tk.Entry(img_row, textvariable=self.image_path,
                                  bg=PANEL, fg=TEXT, insertbackground=TEXT,
                                  relief="flat", highlightbackground=BORDER,
                                  highlightthickness=1, font=("Consolas", 9))
        self.entry_img.pack(side="left", fill="x", expand=True, padx=(0,6))
        self.btn_buscar_img = tk.Button(
            img_row, text="Buscar", bg=BORDER, fg=TEXT,
            activebackground=ACCENT, relief="flat",
            font=("Consolas", 9), cursor="hand2", padx=10,
            command=self._pick_image)
        self.btn_buscar_img.pack(side="left")

        # Opción B: frame del video
        col_b = tk.Frame(opts, bg=BG)
        col_b.pack(side="left", fill="x", expand=True, padx=(20, 0))
        tk.Radiobutton(col_b, text="🎬  Frame del propio video",
                       variable=self.modo, value="frame",
                       bg=BG, fg=TEXT, selectcolor=PANEL,
                       activebackground=BG, font=("Consolas", 9),
                       command=self._actualizar_modo).pack(anchor="w")

        self.btn_abrir_picker = tk.Button(
            col_b, text="⏱  Elegir momento…",
            bg=BORDER, fg=TEXT,
            activebackground=ACCENT, relief="flat",
            font=("Consolas", 9), cursor="hand2", padx=12, pady=4,
            state="disabled",
            command=self._abrir_frame_picker
        )
        self.btn_abrir_picker.pack(anchor="w", pady=(4,0))

        self.lbl_frame_elegido = tk.Label(col_b, text="",
                                          bg=BG, fg=ACCENT2,
                                          font=("Consolas", 8))
        self.lbl_frame_elegido.pack(anchor="w")

        # ── Botón aplicar ──
        self.btn = tk.Button(
            self, text="⚡  APLICAR CAMBIO",
            bg=ACCENT, fg="white", activebackground=ACCENT2,
            font=("Georgia", 11, "bold"), relief="flat",
            cursor="hand2", padx=36, pady=10,
            command=self.aplicar_cambio
        )
        self.btn.pack(pady=20)

        # ── Status ──
        self.status = tk.StringVar(value="Selecciona un video para empezar.")
        tk.Label(self, textvariable=self.status,
                 bg=BG, fg=SUBTEXT, font=("Consolas", 9)).pack()

    def _thumb_panel(self, parent, label, side):
        frame = tk.Frame(parent, bg=PANEL,
                         highlightbackground=BORDER, highlightthickness=1)
        frame.pack(side=side)
        tk.Label(frame, text=label, bg=PANEL, fg=SUBTEXT,
                 font=("Consolas", 8, "bold")).pack(pady=(8,4))
        canvas = tk.Label(frame, bg=DARK_BOX, width=THUMB_W, height=THUMB_H)
        canvas.pack(padx=8, pady=(0,8))
        return canvas, frame

    def _file_row(self, parent, label, var, cmd, row):
        tk.Label(parent, text=label, bg=BG, fg=SUBTEXT,
                 font=("Consolas", 9), width=18, anchor="w").grid(
                     row=row, column=0, sticky="w", pady=6)
        tk.Entry(parent, textvariable=var, bg=PANEL, fg=TEXT,
                 insertbackground=TEXT, relief="flat",
                 highlightbackground=BORDER, highlightthickness=1,
                 font=("Consolas", 9)).grid(
                     row=row, column=1, sticky="ew", padx=(4,6), pady=6)
        tk.Button(parent, text="Buscar", bg=BORDER, fg=TEXT,
                  activebackground=ACCENT, relief="flat",
                  font=("Consolas", 9), cursor="hand2", padx=10,
                  command=cmd).grid(row=row, column=2, pady=6)

    def _actualizar_modo(self):
        modo = self.modo.get()
        # Habilita/deshabilita controles según el modo
        estado_img   = "normal"   if modo == "imagen" else "disabled"
        estado_frame = "normal"   if modo == "frame" and self._duracion else "disabled"

        self.entry_img.configure(state=estado_img)
        self.btn_buscar_img.configure(state=estado_img)
        self.btn_abrir_picker.configure(state=estado_frame)

        # Si cambia a imagen, limpia el frame guardado del preview
        if modo == "imagen":
            self._frame_tmp = None
            self.lbl_frame_elegido.configure(text="")
            ph = make_placeholder(THUMB_W, THUMB_H)
            self.lbl_new.configure(image=ph); self.lbl_new._ph = ph

    # ── Acciones ───────────────────────────────────────────────────────────────

    def _pick_video(self):
        ruta = filedialog.askopenfilename(
            title="Seleccionar video",
            filetypes=[("Video MP4", "*.mp4"), ("Todos", "*.*")])
        if not ruta:
            return
        self.video_path.set(ruta)
        self.status.set("Extrayendo miniatura del video…")
        self.update_idletasks()

        # Duración
        self._duracion = get_video_duration(ruta)
        # Activa el botón picker si el modo es frame
        if self.modo.get() == "frame" and self._duracion:
            self.btn_abrir_picker.configure(state="normal")

        img = extraer_miniatura_video(ruta)
        if img:
            photo = ImageTk.PhotoImage(fit_image(img, THUMB_W, THUMB_H))
            self.lbl_orig.configure(image=photo); self.lbl_orig._photo = photo
            self._ref_orig = photo
            self.status.set(f"Video: {os.path.basename(ruta)}")
        else:
            ph = make_placeholder(THUMB_W, THUMB_H, "no encontrada")
            self.lbl_orig.configure(image=ph); self.lbl_orig._ph = ph
            self.status.set("Video cargado — sin miniatura embedded.")

    def _pick_image(self):
        ruta = filedialog.askopenfilename(
            title="Seleccionar imagen nueva",
            filetypes=[("Imágenes", "*.jpg *.jpeg *.png *.bmp *.webp"),
                       ("Todos", "*.*")])
        if not ruta:
            return
        self.image_path.set(ruta)
        try:
            img   = Image.open(ruta).convert("RGB")
            photo = ImageTk.PhotoImage(fit_image(img, THUMB_W, THUMB_H))
            self.lbl_new.configure(image=photo); self.lbl_new._photo = photo
            self._ref_new   = photo
            self._frame_tmp = None   # limpia frame si había uno
            self.status.set(f"Nueva imagen: {os.path.basename(ruta)}")
        except Exception as e:
            self.status.set(f"Error al abrir imagen: {e}")

    def _abrir_frame_picker(self):
        if not self.video_path.get() or not self._duracion:
            messagebox.showwarning("Sin video", "Primero selecciona un video.")
            return
        FramePickerWindow(
            parent    = self,
            video_path = self.video_path.get(),
            duracion   = self._duracion,
            on_select  = self._on_frame_seleccionado
        )

    def _on_frame_seleccionado(self, img_pil):
        """Callback cuando el usuario confirma un frame en el picker."""
        self._frame_tmp = img_pil
        photo = ImageTk.PhotoImage(fit_image(img_pil.copy(), THUMB_W, THUMB_H))
        self.lbl_new.configure(image=photo); self.lbl_new._photo = photo
        self._ref_new = photo
        self.lbl_frame_elegido.configure(text="✔ Frame seleccionado")
        self.status.set("Frame elegido como nueva miniatura.")

    def aplicar_cambio(self):
        video_orig = self.video_path.get()
        if not video_orig:
            messagebox.showwarning("Sin video", "Selecciona un video primero.")
            return

        modo = self.modo.get()

        # ── Resolver la imagen fuente ──
        imagen_tmp_creada = None   # archivo temporal que debemos borrar al final

        if modo == "imagen":
            imagen_src = self.image_path.get()
            if not imagen_src:
                messagebox.showwarning("Sin imagen", "Selecciona una imagen.")
                return
        else:  # frame
            if not self._frame_tmp:
                messagebox.showwarning("Sin frame",
                                       "Abre el selector y elige un frame primero.")
                return
            # Guardamos el frame PIL como JPEG temporal
            imagen_tmp_creada = tempfile.mktemp(suffix=".jpg")
            self._frame_tmp.save(imagen_tmp_creada, "JPEG", quality=95)
            imagen_src = imagen_tmp_creada

        out_tmp = os.path.join(os.path.dirname(video_orig), "_thumb_tmp_.mp4")

        self.btn.configure(state="disabled", text="Procesando…")
        self.status.set("Procesando con ffmpeg…")
        self.update_idletasks()

        try:
            cmd = [
                FFMPEG_PATH, "-i", video_orig, "-i", imagen_src,
                "-map", "0:v:0", "-map", "0:a?", "-map", "1",
                "-c", "copy", "-disposition:v:1", "attached_pic",
                "-y", out_tmp
            ]
            subprocess.run(cmd, check=True, creationflags=0x08000000)

            time.sleep(1)
            os.remove(video_orig)
            shutil.move(out_tmp, video_orig)
            refrescar_cache_windows(video_orig)

            # Actualiza panel "actual" con la nueva imagen
            if self._ref_new:
                self.lbl_orig.configure(image=self._ref_new)
                self.lbl_orig._photo = self._ref_new
                self._ref_orig = self._ref_new

            # Limpia panel "nueva"
            ph = make_placeholder(THUMB_W, THUMB_H)
            self.lbl_new.configure(image=ph); self.lbl_new._ph = ph
            self._ref_new   = None
            self._frame_tmp = None
            self.image_path.set("")
            self.lbl_frame_elegido.configure(text="")

            self.status.set("✔  Miniatura actualizada correctamente.")
            messagebox.showinfo("¡Listo!",
                                "La miniatura fue reemplazada con éxito.\n"
                                "Pulsa F5 en el Explorador si no la ves aún.")

        except Exception as e:
            for p in (out_tmp,):
                if os.path.exists(p):
                    try: os.remove(p)
                    except: pass
            self.status.set(f"Error: {e}")
            messagebox.showerror("Error", f"No se pudo procesar:\n{e}")

        finally:
            if imagen_tmp_creada and os.path.exists(imagen_tmp_creada):
                try: os.remove(imagen_tmp_creada)
                except: pass
            self.btn.configure(state="normal", text="⚡  APLICAR CAMBIO")


# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    App().mainloop()
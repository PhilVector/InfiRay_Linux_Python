"""
InfiRay Infrarotkamera Live-Viewer
Zeigt Live-Bilder von USB-C Infrarotkameras an
"""

import os
import cv2
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import threading

# OpenCV-Warnungen unterdrücken
os.environ['OPENCV_LOG_LEVEL'] = 'ERROR'
os.environ['OPENCV_VIDEOIO_DEBUG'] = '0'


class InfraredCameraViewer:
    def __init__(self, root):
        self.root = root
        self.root.title("InfiRay Infrarotkamera Viewer")
        self.root.geometry("1000x700")
        
        self.camera = None
        self.is_running = False
        self.current_frame = None
        self.current_frame_gray = None
        
        # Kalibrierungswerte für Temperatur
        self.temp_min = tk.DoubleVar(value=-20.0)
        self.temp_max = tk.DoubleVar(value=400.0)
        
        # Aktueller Mauszeiger-Position
        self.mouse_x = 0
        self.mouse_y = 0
        
        self.setup_ui()
        
    def setup_ui(self):
        # Hauptframe
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Kamera-Auswahl Frame
        selection_frame = ttk.LabelFrame(main_frame, text="Kamera-Auswahl", padding="10")
        selection_frame.grid(row=0, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        ttk.Label(selection_frame, text="Verfügbare Kameras:").grid(row=0, column=0, padx=5)
        
        self.camera_combo = ttk.Combobox(selection_frame, state="readonly", width=40)
        self.camera_combo.grid(row=0, column=1, padx=5)
        
        self.refresh_btn = ttk.Button(selection_frame, text="Aktualisieren", 
                                      command=self.refresh_cameras)
        self.refresh_btn.grid(row=0, column=2, padx=5)
        
        self.connect_btn = ttk.Button(selection_frame, text="Verbinden", 
                                      command=self.connect_camera)
        self.connect_btn.grid(row=0, column=3, padx=5)
        
        self.disconnect_btn = ttk.Button(selection_frame, text="Trennen", 
                                         command=self.disconnect_camera,
                                         state="disabled")
        self.disconnect_btn.grid(row=0, column=4, padx=5)
        
        # Video und Kalibrierungs-Container
        content_frame = ttk.Frame(main_frame)
        content_frame.grid(row=1, column=0, columnspan=3, sticky=(tk.W, tk.E, tk.N, tk.S), pady=5)
        
        # Video Frame (links)
        video_frame = ttk.LabelFrame(content_frame, text="Live-Ansicht", padding="10")
        video_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 5))
        
        self.video_label = ttk.Label(video_frame, text="Keine Kamera verbunden", 
                                     relief=tk.SUNKEN)
        self.video_label.pack(fill=tk.BOTH, expand=True)
        self.video_label.bind('<Motion>', self.on_mouse_move)
        
        # Kalibrierungs-Panel (rechts)
        calibration_frame = ttk.LabelFrame(content_frame, text="Temperatur-Kalibrierung", padding="10")
        calibration_frame.grid(row=0, column=1, sticky=(tk.N, tk.S, tk.E), padx=(5, 0))
        
        # Min Temperatur Slider
        ttk.Label(calibration_frame, text="Min. Temperatur (°C):").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.temp_min_slider = ttk.Scale(calibration_frame, from_=-40, to=100, 
                                         orient=tk.VERTICAL, length=200,
                                         variable=self.temp_min,
                                         command=self.update_calibration)
        self.temp_min_slider.grid(row=1, column=0, padx=10)
        self.temp_min_label = ttk.Label(calibration_frame, text=f"{self.temp_min.get():.1f}°C")
        self.temp_min_label.grid(row=2, column=0)
        
        # Max Temperatur Slider
        ttk.Label(calibration_frame, text="Max. Temperatur (°C):").grid(row=0, column=1, sticky=tk.W, pady=5)
        self.temp_max_slider = ttk.Scale(calibration_frame, from_=50, to=600, 
                                         orient=tk.VERTICAL, length=200,
                                         variable=self.temp_max,
                                         command=self.update_calibration)
        self.temp_max_slider.grid(row=1, column=1, padx=10)
        self.temp_max_label = ttk.Label(calibration_frame, text=f"{self.temp_max.get():.1f}°C")
        self.temp_max_label.grid(row=2, column=1)
        
        # Temperatur-Anzeige
        ttk.Separator(calibration_frame, orient=tk.HORIZONTAL).grid(row=3, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=10)
        ttk.Label(calibration_frame, text="Temperatur unter Mauszeiger:", font=('Arial', 10, 'bold')).grid(row=4, column=0, columnspan=2, pady=5)
        self.temp_display = ttk.Label(calibration_frame, text="---", 
                                     font=('Arial', 24, 'bold'),
                                     foreground='red')
        self.temp_display.grid(row=5, column=0, columnspan=2, pady=10)
        
        # Reset Button
        ttk.Button(calibration_frame, text="Kalibrierung zurücksetzen", 
                  command=self.reset_calibration).grid(row=6, column=0, columnspan=2, pady=10)
        
        content_frame.columnconfigure(0, weight=1)
        content_frame.rowconfigure(0, weight=1)
        
        # Status Frame
        status_frame = ttk.Frame(main_frame)
        status_frame.grid(row=2, column=0, columnspan=3, sticky=(tk.W, tk.E), pady=5)
        
        self.status_label = ttk.Label(status_frame, text="Bereit", relief=tk.SUNKEN)
        self.status_label.pack(fill=tk.X)
        
        # Grid-Gewichte für Resize
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(0, weight=1)
        main_frame.rowconfigure(1, weight=1)
        
        # Kameras beim Start laden
        self.refresh_cameras()
    
    def update_calibration(self, event=None):
        """Aktualisiert die Kalibrierungs-Labels"""
        self.temp_min_label.config(text=f"{self.temp_min.get():.1f}°C")
        self.temp_max_label.config(text=f"{self.temp_max.get():.1f}°C")
    
    def reset_calibration(self):
        """Setzt die Kalibrierung auf Standardwerte zurück"""
        self.temp_min.set(-20.0)
        self.temp_max.set(400.0)
        self.update_calibration()
    
    def on_mouse_move(self, event):
        """Wird aufgerufen wenn die Maus über das Bild bewegt wird"""
        if self.current_frame_gray is not None:
            # Hole Bildgröße vom Label
            label_width = self.video_label.winfo_width()
            label_height = self.video_label.winfo_height()
            
            # Berechne Pixel-Position im Original-Bild
            img_height, img_width = self.current_frame_gray.shape
            
            # Skaliere Mausposition auf Bildgröße
            x = int((event.x / label_width) * img_width)
            y = int((event.y / label_height) * img_height)
            
            # Prüfe ob Position im Bild ist
            if 0 <= x < img_width and 0 <= y < img_height:
                # Hole Pixelwert (0-255)
                pixel_value = self.current_frame_gray[y, x]
                
                # Berechne Temperatur basierend auf Kalibrierung
                temp_range = self.temp_max.get() - self.temp_min.get()
                temperature = self.temp_min.get() + (pixel_value / 255.0) * temp_range
                
                # Aktualisiere Anzeige
                self.temp_display.config(text=f"{temperature:.1f}°C")
            else:
                self.temp_display.config(text="---")
        else:
            self.temp_display.config(text="---")
        
    def refresh_cameras(self):
        """Sucht nach verfügbaren Kameras"""
        self.status_label.config(text="Suche nach Kameras...")
        self.root.update_idletasks()
        self.camera_combo['values'] = []
        
        available_cameras = []
        
        # Teste bis zu 5 mögliche Kamera-Indizes
        # Verwende DirectShow Backend unter Windows für schnellere Erkennung
        for i in range(5):
            try:
                # Verwende CAP_DSHOW Backend unter Windows
                cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
                
                # Timeout setzen
                cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 1000)
                
                if cap.isOpened():
                    # Versuche ein Frame zu lesen
                    ret, frame = cap.read()
                    if ret and frame is not None:
                        available_cameras.append(f"Kamera {i}")
                    cap.release()
                else:
                    cap.release()
            except Exception as e:
                # Ignoriere Fehler beim Öffnen nicht vorhandener Kameras
                pass
        
        if available_cameras:
            self.camera_combo['values'] = available_cameras
            self.camera_combo.current(0)
            self.status_label.config(text=f"{len(available_cameras)} Kamera(s) gefunden")
        else:
            self.status_label.config(text="Keine Kameras gefunden")
            messagebox.showwarning("Warnung", 
                                  "Keine Kameras gefunden.\n"
                                  "Stellen Sie sicher, dass die InfiRay Kamera angeschlossen ist.")
    
    def connect_camera(self):
        """Verbindet mit der ausgewählten Kamera"""
        if not self.camera_combo.get():
            messagebox.showerror("Fehler", "Bitte wählen Sie eine Kamera aus")
            return
        
        # Extrahiere Kamera-Index
        camera_text = self.camera_combo.get()
        camera_index = int(camera_text.split()[-1])
        
        # Verwende DirectShow Backend unter Windows
        self.camera = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
        
        if not self.camera.isOpened():
            messagebox.showerror("Fehler", 
                               f"Konnte Kamera {camera_index} nicht öffnen")
            self.camera = None
            return
        
        # Setze optimale Einstellungen für Infrarotkameras
        self.camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.camera.set(cv2.CAP_PROP_FPS, 30)
        
        self.is_running = True
        self.connect_btn.config(state="disabled")
        self.disconnect_btn.config(state="normal")
        self.camera_combo.config(state="disabled")
        self.refresh_btn.config(state="disabled")
        
        self.status_label.config(text=f"Verbunden mit Kamera {camera_index}")
        
        # Starte Video-Thread
        self.video_thread = threading.Thread(target=self.update_frame, daemon=True)
        self.video_thread.start()
    
    def disconnect_camera(self):
        """Trennt die Kameraverbindung"""
        self.is_running = False
        
        if self.camera:
            self.camera.release()
            self.camera = None
        
        self.video_label.config(image="", text="Keine Kamera verbunden")
        self.connect_btn.config(state="normal")
        self.disconnect_btn.config(state="disabled")
        self.camera_combo.config(state="readonly")
        self.refresh_btn.config(state="normal")
        self.status_label.config(text="Verbindung getrennt")
    
    def update_frame(self):
        """Aktualisiert das Video-Frame kontinuierlich"""
        while self.is_running:
            if self.camera and self.camera.isOpened():
                ret, frame = self.camera.read()
                
                if ret:
                    # InfiRay-Kameras geben oft ein doppeltes Bild aus:
                    # Oben: Graustufenbild, Unten: Farbiges/verarbeitetes Bild
                    height = frame.shape[0]
                    width = frame.shape[1]
                    
                    # Prüfe ob das Bild doppelt ist (typisch für InfiRay)
                    if height > width:
                        # Nehme nur die obere Hälfte (Graustufenbild)
                        frame = frame[0:height//2, :]
                    
                    # Drehe das Bild um 180 Grad
                    frame = cv2.rotate(frame, cv2.ROTATE_180)
                    
                    # Konvertiere zu Graustufen wenn nötig und wende Colormap an
                    if len(frame.shape) == 3:
                        # Konvertiere zu Graustufen für bessere Infrarot-Darstellung
                        frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    else:
                        frame_gray = frame
                    
                    # Speichere Graustufenbild für Temperaturberechnung
                    self.current_frame_gray = frame_gray.copy()
                    
                    # Wende INFERNO Colormap an (besser für Wärmebilder)
                    frame_colored = cv2.applyColorMap(frame_gray, cv2.COLORMAP_INFERNO)
                    
                    # Konvertiere BGR zu RGB
                    frame_rgb = cv2.cvtColor(frame_colored, cv2.COLOR_BGR2RGB)
                    
                    # Hole aktuelle Label-Größe für dynamisches Skalieren
                    label_width = self.video_label.winfo_width()
                    label_height = self.video_label.winfo_height()
                    
                    # Verwende Mindestgröße falls Label noch nicht gerendert wurde
                    if label_width < 10:
                        label_width = 640
                    if label_height < 10:
                        label_height = 480
                    
                    # Berechne Skalierung unter Beibehaltung des Seitenverhältnisses
                    img_height, img_width = frame_rgb.shape[:2]
                    scale = min(label_width / img_width, label_height / img_height)
                    new_width = int(img_width * scale)
                    new_height = int(img_height * scale)
                    
                    # Resize für Anzeige
                    frame_resized = cv2.resize(frame_rgb, (new_width, new_height))
                    
                    # Konvertiere zu PIL Image
                    image = Image.fromarray(frame_resized)
                    photo = ImageTk.PhotoImage(image=image)
                    
                    # Aktualisiere Label im Hauptthread
                    self.video_label.config(image=photo, text="")
                    self.video_label.image = photo
                else:
                    self.status_label.config(text="Fehler beim Lesen des Frames")
            
            # Kleine Pause um CPU-Last zu reduzieren
            self.root.update_idletasks()
            self.root.update()
    
    def on_closing(self):
        """Aufräumen beim Schließen"""
        self.is_running = False
        if self.camera:
            self.camera.release()
        self.root.destroy()


def main():
    root = tk.Tk()
    app = InfraredCameraViewer(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()


if __name__ == "__main__":
    main()

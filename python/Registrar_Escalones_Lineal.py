# -*- coding: utf-8 -*-
"""
INCUBADORA - REGISTRO POR ESCALONES EN SPYDER (Windows)

1) En Arduino IDE: cargar Ensayo_Escalones_Lineal.ino.
2) CERRAR Monitor Serial / Tera Term.
3) pip install pyserial
4) Ejecutar en Spyder (F5); en ventana pulsar CONECTAR y luego INICIAR.
5) BASE 60 s -> 15 -> 30 -> 45 -> 60 -> 75%.
   Pulsar SIGUIENTE solo tras estabilizar cada etapa; al final apaga.
6) DETENER en cualquier momento.

IMPORTANTE: No energizar el bombillo sin proteccion termica independiente.
La potencia solicitada y estimada NO son potencia electrica medida.
"""
import csv
import datetime as dt
import pathlib
import tkinter as tk
import time
from collections import deque
from tkinter import ttk, messagebox

try:
    import serial
except ImportError as exc:
    raise SystemExit("Falta pyserial. Ejecuta: pip install pyserial") from exc

BAUDIOS = 115200
COM_PREDETERMINADO = "COM3"
CARPETA = pathlib.Path.home() / "Downloads"
CAMPOS = ["tiempo_s", "temperatura_C", "potencia_solicitada_pct",
          "etapa", "estado", "tiempo_etapa_s", "nivel_dimmer", "potencia_estimada_pct"]

class Aplicacion:
    def __init__(self, root):
        self.root = root
        root.title("Incubadora - Ensayo por escalones compensados")
        root.geometry("720x490")
        root.minsize(670, 440)
        self.puerto = None
        self.archivo = None
        self.escritor = None
        self.ruta = None
        self.filas = 0
        self.iniciado = False
        self.terminado = False
        self.ultimo_ping = dt.datetime.min
        self.historial = deque()  # ultimos 10 minutos para estimar pendiente
        self.buffer_serie = bytearray()
        self.ultima_recepcion = None
        self.listo = False

        self.puerto_texto = tk.StringVar(value=COM_PREDETERMINADO)
        self.estado_texto = tk.StringVar(value="Sin conectar")
        self.datos_texto = tk.StringVar(value="Temperatura: -- °C     Nivel: --%     Etapa: --")
        self.tiempo_texto = tk.StringVar(value="Tiempo: -- s     Guardados: 0")
        self.pendiente_texto = tk.StringVar(value="Tendencia 10 min: -- °C/min")
        self.ruta_texto = tk.StringVar(value="CSV: --")

        panel = ttk.Frame(root, padding=14)
        panel.pack(fill="both", expand=True)
        barra = ttk.Frame(panel)
        barra.pack(fill="x")
        ttk.Label(barra, text="Puerto USB:").pack(side="left")
        ttk.Entry(barra, textvariable=self.puerto_texto, width=9).pack(side="left", padx=6)
        self.b_conectar = ttk.Button(barra, text="CONECTAR", command=self.conectar)
        self.b_conectar.pack(side="left", padx=5)

        ttk.Label(panel, textvariable=self.estado_texto, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(15, 9))
        ttk.Label(panel, textvariable=self.datos_texto, font=("Segoe UI", 11)).pack(anchor="w", pady=3)
        ttk.Label(panel, textvariable=self.tiempo_texto).pack(anchor="w", pady=3)
        ttk.Label(panel, textvariable=self.pendiente_texto).pack(anchor="w", pady=3)
        ttk.Label(panel, textvariable=self.ruta_texto, wraplength=660).pack(anchor="w", pady=(4, 15))

        botones = ttk.Frame(panel)
        botones.pack(fill="x", pady=4)
        self.b_iniciar = ttk.Button(botones, text="INICIAR", command=self.iniciar, state="disabled")
        self.b_iniciar.pack(side="left", padx=(0, 8))
        self.b_siguiente = ttk.Button(botones, text="SIGUIENTE ETAPA", command=self.siguiente, state="disabled")
        self.b_siguiente.pack(side="left", padx=8)
        self.b_detener = ttk.Button(botones, text="DETENER", command=self.detener, state="disabled")
        self.b_detener.pack(side="left", padx=8)

        ttk.Label(panel, text="Mensajes del ESP32:").pack(anchor="w", pady=(12, 3))
        marco_log = ttk.Frame(panel)
        marco_log.pack(fill="both", expand=True)
        barra_log = ttk.Scrollbar(marco_log)
        barra_log.pack(side="right", fill="y")
        self.bitacora = tk.Text(marco_log, height=10, state="disabled", wrap="word",
                               yscrollcommand=barra_log.set)
        self.bitacora.pack(side="left", fill="both", expand=True)
        barra_log.configure(command=self.bitacora.yview)
        ttk.Label(panel, text="La etapa NO cambia sola: espera a la estabilización y pulsa SIGUIENTE. "
                                 "El fusible eléctrico no sustituye al corte térmico independiente.",
                  wraplength=660).pack(anchor="w", pady=(8, 0))
        root.protocol("WM_DELETE_WINDOW", self.salir)
        root.after(150, self.actualizar)

    def escribir(self, texto):
        self.bitacora.configure(state="normal")
        self.bitacora.insert("end", str(texto) + "\n")
        self.bitacora.see("end")
        self.bitacora.configure(state="disabled")

    def conectar(self):
        if self.puerto is not None:
            return
        try:
            self.puerto = serial.Serial(self.puerto_texto.get().strip(), BAUDIOS, timeout=0,
                                       write_timeout=0.5)
        except (serial.SerialException, OSError) as exc:
            messagebox.showerror("Puerto no disponible", str(exc))
            return
        self.estado_texto.set("Conectado. Esperando confirmación LISTO del ESP32...")
        self.escribir("Puerto abierto; el ESP32 puede reiniciarse al conectar.")
        self.b_conectar.configure(state="disabled")
        self.b_iniciar.configure(state="disabled")  # Esperar # LISTO despues del reinicio del ESP32
        self.b_detener.configure(state="disabled")

    def enviar(self, mensaje):
        if self.puerto is None or not self.puerto.is_open:
            return False
        try:
            self.puerto.write((mensaje + "\n").encode("ascii"))
            return True
        except (serial.SerialException, OSError) as exc:
            self.error_serial(exc)
            return False

    def iniciar(self):
        if self.iniciado:
            return
        if not messagebox.askyesno("Comprobación de seguridad",
                "¿Está instalada y verificada una protección TÉRMICA independiente "
                "(además del fusible eléctrico), y el montaje de red está cerrado "
                "y supervisado?\n\nSin esa protección no inicies el calentamiento."):
            return
        try:
            CARPETA.mkdir(parents=True, exist_ok=True)
            marca = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            self.ruta = CARPETA / ("ensayo_LINEAL_15a75_" + marca + ".csv")
            self.archivo = self.ruta.open("x", newline="", encoding="utf-8")
            self.escritor = csv.writer(self.archivo)
            self.escritor.writerow(CAMPOS)
            self.archivo.flush()
        except OSError as exc:
            messagebox.showerror("Error creando CSV", str(exc))
            return
        if not self.enviar("START"):
            self.cerrar_archivo()
            return
        self.iniciado = True
        self.ultima_recepcion = time.monotonic()
        self.estado_texto.set("Iniciando BASE: 60 s sin calentamiento")
        self.ruta_texto.set("CSV: " + str(self.ruta))
        self.b_iniciar.configure(state="disabled")
        self.b_detener.configure(state="normal")
        self.escribir("START enviado. La etapa del 15% se activa tras 60 s de BASE.")

    def siguiente(self):
        if not self.iniciado or self.terminado:
            return
        self.enviar("NEXT")
        self.b_siguiente.configure(state="disabled")  # se habilita con # ETAPA
        self.escribir("NEXT enviado.")

    def detener(self):
        if self.puerto is not None:
            self.enviar("STOP")
            self.escribir("STOP enviado al ESP32.")
            self.terminado = True
            self.b_siguiente.configure(state="disabled")
            self.b_iniciar.configure(state="disabled")
            self.estado_texto.set("STOP solicitado; comprobar bombillo apagado.")
            self.cerrar_archivo()

    def cerrar_archivo(self):
        if self.archivo is not None:
            try:
                self.archivo.flush()
                self.archivo.close()
            except OSError:
                pass
            self.archivo = None
            self.escritor = None

    def error_serial(self, exc):
        self.escribir("ERROR DE PUERTO: " + str(exc))
        self.estado_texto.set("Comunicación perdida. Verifica apagado físico.")
        self.terminado = True
        self.b_iniciar.configure(state="disabled")
        self.b_siguiente.configure(state="disabled")
        self.cerrar_archivo()
        if self.puerto is not None:
            try:
                self.puerto.close()
            except OSError:
                pass
        self.puerto = None

    def procesar_linea(self, linea):
        if linea.startswith("#"):
            self.escribir(linea)
            if linea.startswith("# LISTO,") and self.iniciado and not self.terminado:
                self.escribir("ALERTA: ESP32 reiniciado durante el ensayo.")
                self.detener()
                return
            if linea.startswith("# LISTO,") and not self.iniciado:
                self.listo = True
                self.estado_texto.set("ESP32 listo. Pulsa INICIAR para comenzar la BASE.")
                self.b_iniciar.configure(state="normal")
            if linea.startswith("# ETAPA,"):
                _, numero, nivel = (linea.split(",") + ["", ""])[:3]
                self.estado_texto.set("Etapa " + numero + ": " + nivel + "% potencia nominal")
                self.b_siguiente.configure(state="normal")
                self.historial.clear()
            elif linea.startswith("# FIN,"):
                self.estado_texto.set(linea.replace("# FIN,", "Finalizado: "))
                self.terminado = True
                self.b_siguiente.configure(state="disabled")
                self.b_iniciar.configure(state="disabled")
                self.cerrar_archivo()
            return
        if not linea.startswith("DATA,"):
            if linea:
                self.escribir("Mensaje: " + linea)
            return
        partes = linea.split(",")
        if len(partes) != 9:
            return
        try:
            tiempo = float(partes[1]); t = float(partes[2]); nivel = int(partes[3])
            etapa = int(partes[4]); fase = partes[5]; tiempo_etapa = float(partes[6])
            nivel_real = int(partes[7]); estimada = float(partes[8])
        except ValueError:
            return
        self.ultima_recepcion = time.monotonic()
        self.escribir(f"{fase} | Total: {tiempo:.1f} s | Etapa: {tiempo_etapa:.1f} s | T: {t:.3f} °C | Consigna: {nivel}% | Dimmer: {nivel_real}")
        if self.escritor is not None:
            try:
                self.escritor.writerow([tiempo, t, nivel, etapa, fase, tiempo_etapa, nivel_real, estimada])
                self.archivo.flush()
                self.filas += 1
            except OSError as exc:
                self.escribir("Error guardando CSV: " + str(exc))
                self.enviar("STOP")
                self.terminado = True
                self.cerrar_archivo()
                return
        self.datos_texto.set(f"Temperatura: {t:.3f} °C     Consigna: {nivel}% | Dimmer: {nivel_real}     Etapa: {etapa} ({fase})")
        self.tiempo_texto.set(f"Tiempo total: {tiempo:.1f} s    Tiempo etapa: {tiempo_etapa:.1f} s    Guardados: {self.filas}")
        if fase == "ESCALON":
            self.historial.append((tiempo, t))
            while self.historial and tiempo - self.historial[0][0] > 600:
                self.historial.popleft()
            if len(self.historial) >= 120 and tiempo - self.historial[0][0] >= 540:
                x = [p[0] for p in self.historial]
                y = [p[1] for p in self.historial]
                xm = sum(x) / len(x); ym = sum(y) / len(y)
                den = sum((v-xm)**2 for v in x)
                pendiente = (sum((a-xm)*(b-ym) for a,b in zip(x,y)) / den) * 60 if den else 0
                self.pendiente_texto.set(f"Tendencia últimos 10 min: {pendiente:+.4f} °C/min (orientativo)")
            else:
                self.pendiente_texto.set("Tendencia últimos 10 min: calculando...")
        else:
            self.pendiente_texto.set("Tendencia últimos 10 min: --")

    def actualizar(self):
        if self.puerto is not None and self.puerto.is_open:
            ahora = dt.datetime.now()
            if (ahora - self.ultimo_ping).total_seconds() >= 2:
                self.enviar("PING")
                if not self.listo and not self.iniciado and not self.terminado:
                    self.enviar("STATUS")
                self.ultimo_ping = ahora
            try:
                # Lectura sin bloqueo con acumulador: nunca perder lineas partidas
                # por las transferencias USB/serial.
                disponibles = self.puerto.in_waiting
                if disponibles:
                    self.buffer_serie.extend(self.puerto.read(disponibles))
                    if len(self.buffer_serie) > 16384:
                        self.buffer_serie.clear()
                        self.escribir("Buffer serial saturado, se reinicio la lectura.")
                    while b"\n" in self.buffer_serie:
                        raw, _, restante = self.buffer_serie.partition(b"\n")
                        self.buffer_serie = bytearray(restante)
                        self.procesar_linea(raw.decode("utf-8", errors="replace").strip())
            except (serial.SerialException, OSError) as exc:
                self.error_serial(exc)
        if (self.iniciado and not self.terminado and self.ultima_recepcion is not None
                and time.monotonic() - self.ultima_recepcion > 10):
            self.escribir("ALERTA: más de 10 s sin mediciones DATA. Ensayo detenido por seguridad.")
            self.detener()
            self.estado_texto.set("Sin datos: STOP solicitado. Verifica apagado físico.")
        self.root.after(150, self.actualizar)

    def salir(self):
        if self.puerto is not None:
            self.enviar("STOP")
            try:
                self.puerto.close()
            except OSError:
                pass
        self.cerrar_archivo()
        self.root.destroy()

if __name__ == "__main__":
    ventana = tk.Tk()
    Aplicacion(ventana)
    ventana.mainloop()

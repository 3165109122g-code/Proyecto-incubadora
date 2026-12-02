# Instalación y ejecución

## Software

- Arduino IDE: https://www.arduino.cc/en/software
- Paquete de placas ESP32 de Espressif en el gestor de placas. Seleccionar ESP32 Dev Module según los sketches.
- Bibliotecas Arduino: OneWire, DallasTemperature, rbdimmerESP32 (debe ser la versión que expone `rbdimmer_init`, `rbdimmer_register_zero_cross` y `RBDIMMER_CURVE_LINEAR`). Las versiones históricas exactas no fueron suministradas.
- Python, por ejemplo con Anaconda (https://www.anaconda.com/download) y Spyder (https://www.spyder-ide.org/). Se necesita Tkinter y acceso serial para las interfaces.

Desde una terminal en la raíz del repositorio y en el entorno Python elegido:

```bash
python -m pip install -r requirements.txt
```

Usar ese mismo entorno en Spyder. Tkinter suele estar incluido en Python para Windows; verificar con `python -m tkinter`. No se requieren MATLAB ni Tera Term para ejecutar los scripts incluidos. Las versiones de NumPy, SciPy, Numba, pandas y matplotlib no se fijan porque no se conoce el entorno original.

## Análisis sin hardware

```bash
python modelado/Identificacion_Funciones_Transferencia.py
python optimizacion/Busqueda_PI_Evolucion_Diferencial.py
python optimizacion/Busqueda_PID_Evolucion_Diferencial.py
python optimizacion/Busqueda_PD_Evolucion_Diferencial.py
python resultados/analizar_ensayos.py
```

En Spyder también se puede abrir cada script y ejecutarlo con F5. El ajuste de identificación reconstruye el método, por lo que puede dar valores ligeramente diferentes de los históricos. Los scripts de búsqueda contienen simulaciones; las ejecuciones pueden variar según las versiones de software.

## Correspondencia firmware – interfaz

| Etapa | Sketch | Interfaz |
|---|---|---|
| Identificación a lazo abierto | `firmware/Ensayo_Escalones_Lineal/Ensayo_Escalones_Lineal.ino` | `python/Registrar_Escalones_Lineal.py` |
| Control a lazo cerrado | `firmware/Control_Unificado/Control_Unificado.ino` | `python/HMI_Incubadora_Desplazamiento.py` |

Las interfaces utilizan puerto serial configurable (COM3 por defecto) y guardan CSV en Descargas. No abrir simultáneamente el monitor serial de Arduino y la interfaz Python. Para el PD+FF se introduce la temperatura ambiente medida. El botón del ventilador registra una marca, no conmuta el motor.

La identificación y el control son firmwares alternativos, no se cargan simultáneamente. La etapa de identificación incluye un escalón de 75 % que no está validado por el ensayo disponible. La reproducción física queda condicionada a la revisión de seguridad de [hardware](../hardware/README.md).

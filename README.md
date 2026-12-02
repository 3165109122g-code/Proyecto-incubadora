# Incubadora experimental | Control PI, PID y PD+FF

Proyecto académico de control térmico con ESP32, DS18B20 y dimmer RobotDyn. Incluye identificación por escalones, sintonización por evolución diferencial, control digital, supervisión mediante HMI y ensayos experimentales.

**Prototipo de laboratorio sin pacientes. No es un dispositivo médico ni un montaje eléctrico certificado.** Lee [las advertencias](hardware/README.md) antes de considerar cualquier prueba física.

![Vista lateral del prototipo](hardware/fotografias/vista_lateral.png)

## Especificaciones

| Parámetro | Valor |
|---|---|
| Microcontrolador | ESP32 DevKit V1 (ESP-WROOM-32) |
| Sensor | DS18B20 |
| Actuador | Dimmer RobotDyn y bombillo incandescente de 100 W |
| Perturbación | Ventilador independiente de 24 V DC, accionamiento manual |
| Muestreo | 3 s |
| Referencia del control | 32–41 °C |
| Consigna de potencia del control | 0–60 % |
| Comunicación serial | 115200 baudios; COM3 predeterminado, configurable |

Modelo nominal histórico (entrada en puntos porcentuales):

$$G(s)=\frac{0.409513}{553.3462s+1}$$

| Controlador | Kp | Ki | Kd |
|---|---:|---:|---:|
| PI | 22.9 | 0.121 | 0 |
| PID | 33.5 | 0.146 | 450.2 |
| PD + prealimentación | 33.7 | 0 | 574.1 |

El PD implementado utiliza prealimentación estática basada en temperatura ambiente; no es PD puro. La potencia registrada es una estimación, no una medición eléctrica.

## Organización

| Carpeta | Contenido |
|---|---|
| [firmware](firmware/) | Dos sketches Arduino independientes: control e identificación. |
| [python](python/) | Interfaz HMI y registro de escalones. |
| [modelado](modelado/) | Identificación por mínimos cuadrados (reconstrucción). |
| [optimizacion](optimizacion/) | Tres scripts de búsqueda por evolución diferencial y simulación. |
| [datos](datos/) | 13 CSV originales, inventario y explicación de columnas. |
| [hardware](hardware/) | Fotografías, pines documentados y esquema ilustrativo no validado. |
| [documentacion](documentacion/) | Memoria técnica y nota de actualización. |
| [resultados](resultados/) | Script de análisis descriptivo y gráficas. |

## Reproducción

1. Consulta [instalación y ejecución](documentacion/Instalacion.md).
2. Para reproducir la identificación **sin conectar la planta**, ejecuta `python modelado/Identificacion_Funciones_Transferencia.py`.
3. Para la sintonización offline, ejecuta los scripts de `optimizacion/` individualmente.
4. Para analizar los CSV existentes, ejecuta `python resultados/analizar_ensayos.py` desde la raíz.
5. El firmware y las interfaces requieren hardware verificado; no energizar la etapa de potencia sin protección independiente y revisión técnica.

## Datos disponibles

- Identificación: 4.142 muestras, escalones 0–15–30–45–60 % efectivamente registrados.
- Control: 18.345 muestras en 12 ensayos (5 PI, 3 PID, 4 PD).
- Se conservan los CSV sin modificar, incluyendo transitorios, perturbaciones y ensayos incompletos.

La memoria original cubre datos hasta el 30 de noviembre de 2026. Los dos ensayos del 2 de diciembre se incluyen en el repositorio y en la nota complementaria, no como modificaciones de la memoria original.

## Alcance y pendientes

Los scripts PI y PID/PD simulan perturbaciones diferentes; no se comparan directamente sus costos J sin igualar escenarios. No se han verificado versiones exactas de las bibliotecas Arduino, ni compilado o probado los sketches en hardware durante esta preparación. El esquema ilustrativo tiene errores y no es una guía de cableado. Autores, afiliación y licencia pendientes de confirmación. Se recomienda un repositorio privado hasta revisar esos puntos.

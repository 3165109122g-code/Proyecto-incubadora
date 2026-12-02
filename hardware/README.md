# Hardware y seguridad

Las fotografías muestran el prototipo experimental y la electrónica de control. No permiten certificar aislamiento, protecciones o conexiones de red.

| Señal (según los sketches) | GPIO |
|---|---|
| DS18B20 DATA | 27 |
| Zero cross | 26 |
| DIM / disparo de fase | 25 |

El DS18B20 utiliza una resistencia pull-up de 4.7 kΩ a 3.3 V. El ventilador es independiente del ESP32; la HMI solo registra su activación manual.

**Advertencia:** el [esquema original](referencia_no_validada/Esquema_original.png) fue generado como ilustración. Presenta una línea gráfica errónea entre GPIO27 y GND del dimmer; GPIO27 corresponde a DATA del sensor. Tampoco representa adecuadamente protecciones de red, fusible ni corte térmico independiente. No usar para cablear. No se ha confirmado el pinout físico o tensión VCC requerida del modelo específico RobotDyn. Solicitar revisión por una persona competente antes de energizar.

La etapa de 120 VAC debe estar aislada, encerrada y protegida; no colocar tensión de red en protoboard. El fusible eléctrico no sustituye un corte térmico independiente. Los límites de software y STOP no garantizan seguridad eléctrica o térmica. El firmware histórico de escalones incluye 75 % y corte software a 77 °C; no es una condición validada por los CSV entregados ni una temperatura segura del montaje. No repetir pruebas de calentamiento sin revisión técnica y supervisión. Uso exclusivamente académico, sin pacientes.

## Fotografías

- [Vista lateral](fotografias/vista_lateral.png)
- [Vista frontal](fotografias/vista_frontal.png)
- [Electrónica](fotografias/electronica.jpeg)

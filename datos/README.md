# Datos originales

El inventario `inventario.csv` contiene ruta, número de registros, rango temporal, referencias, marcas de ventilador y SHA-256 del contenido original. Los archivos no fueron editados. Solo se retiró el sufijo de descarga `(2)` del CSV de identificación para que coincida con el nombre esperado por el script.

- `identificacion/`: 4.142 registros; el nombre histórico menciona 75 %, pero los registros finalizan en 60 %.
- `control/PI/`, `control/PID/`, `control/PD/`: datos de lazo cerrado. Los CSV antiguos tienen menos columnas que los recientes; no se rellenan ni se alteran.
- `tiempo_s`: tiempo transcurrido en segundos; `temperatura_C`: temperatura medida; `referencia_C`: consigna térmica; `temperatura_filtrada_C`: medición filtrada; `error_C`: referencia menos medición; `error_filtrado_C`: error empleado por el control.
- `potencia_solicitada_pct`: consigna de potencia; `potencia_estimada_pct`: estimación del modelo del dimmer; `nivel_dimmer`: nivel interno. P/I/D/FF son contribuciones al control en puntos porcentuales, si existen.
- `ventilador_marca`: marca manual 0/1, no medición independiente del estado del ventilador. `ambiente_C` es el valor introducido cuando corresponde, no una segunda lectura de sensor necesariamente.
- `frecuencia_Hz`, `estado`, `Kp`, `Ki`, `Kd`, `controlador`: telemetría y configuración, cuando disponibles.

Los ensayos difieren en referencias, duración, ambiente y perturbaciones. Las marcas no prueban por sí solas condiciones equivalentes ni que se haya alcanzado equilibrio. Las pruebas fallidas o incompletas deben permanecer identificadas, no eliminarse.

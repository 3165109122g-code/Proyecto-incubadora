# Análisis descriptivo de ensayos

`analizar_ensayos.py` es un script nuevo para el repositorio. Genera una tabla de métricas descriptivas por archivo y una gráfica por ensayo de control en `generados/`. La tabla usa el tiempo real registrado para integrar el error absoluto mediante trapecios; el MAE final se calcula con hasta las últimas 100 muestras. Los indicadores de todo el archivo incluyen cambios de consigna y perturbaciones; no son una comparación de desempeño bajo condiciones iguales. No sustituye las métricas ni el protocolo de la memoria.

`referencia/` contiene una ejecución de ejemplo de los 12 CSV, incluida para consultar los resultados sin ejecutar código.

# Nota de actualización — 2 de diciembre de 2026

La memoria técnica original se conserva íntegra. Cubre ensayos hasta el 30/11/2026. Los registros adicionales del 02/12/2026 son:

| Ensayo | Muestras | Referencias registradas | Marca de ventilador |
|---|---:|---|---|
| PID 14:53:48 | 831 | 33, 35 °C | 0 y 1 |
| PD 15:39:13 | 444 | 35 °C | 0 y 1 |

Estos dos CSV se incorporan a `datos/control/` y al inventario. Son registros de condiciones no necesariamente equivalentes; no se declara un ganador a partir de ellos. El cálculo descriptivo puede repetirse con `resultados/analizar_ensayos.py`.

## Cambios realizados para publicar

- Se copiaron códigos, imágenes y CSV; se agruparon los sketches en carpetas con el mismo nombre de su archivo `.ino`.
- Se retiraron sufijos de descarga `(1)`/`(2)` de los nombres de los tres últimos códigos y del CSV de identificación. Solo se adaptó la ruta de búsqueda del CSV en el script de identificación.
- Se agregaron README, dependencias, inventario, notas y un script de análisis nuevo.
- Se preservó el esquema original en una carpeta de referencia no validada. No se afirma que la protección eléctrica esté instalada.
- No se asignó licencia, autores ni versiones históricas de bibliotecas sin confirmación.

# Sintonización computacional

Los tres scripts conservan los siete modelos históricos, tres referencias (32, 37 y 41 °C), muestreo de 3 s y saturación de 0 a 60 %. La función objetivo penaliza IAE medio y máximo, sobreimpulso máximo, MAE final máximo y variación total media.

El PI está documentado como reconstrucción del algoritmo original y usa perturbación equivalente de −5 °C. PID y PD usan por defecto −3 °C. Para una comparación justa se deben simular las mismas condiciones. El script PD evalúa tanto PD puro como PD compensado, pero sus candidatos fijos no coinciden necesariamente con el PD+FF finalmente implementado (33.7, 574.1). No se ha sustituido ni ocultado ningún candidato. La evolución diferencial es un método de búsqueda numérica y no garantiza el óptimo global.

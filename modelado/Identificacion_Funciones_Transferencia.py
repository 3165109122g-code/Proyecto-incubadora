"""Incubadora: reconstrucción del ajuste por mínimos cuadrados.
Ejecutar en Spyder (F5). No requiere ESP32 ni MATLAB.
Requisitos: numpy, pandas, scipy, matplotlib.
Las entradas se normalizan: u = potencia_solicitada_pct / 100.
Este programa reconstruye el método, no es el script histórico exacto.
"""
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import least_squares
import matplotlib.pyplot as plt

NOMBRE = 'ensayo_LINEAL_15a75_20261127_230450_468147.csv'
# Buscar el CSV junto al script o en Descargas.
rutas = [Path(__file__).resolve().parent.parent / 'datos' / 'identificacion' / NOMBRE,
         Path(__file__).resolve().parent / NOMBRE, Path.home() / 'Downloads' / NOMBRE]
archivo = next((p for p in rutas if p.is_file()), None)
if archivo is None:
    from tkinter import Tk, filedialog
    root = Tk(); root.withdraw()
    ruta = filedialog.askopenfilename(title='Seleccionar CSV de identificación', filetypes=[('CSV','*.csv')])
    root.destroy()
    if not ruta:
        raise SystemExit('No se seleccionó ningún archivo.')
    archivo = Path(ruta)

d = pd.read_csv(archivo).sort_values('tiempo_s').reset_index(drop=True)
cols = ['tiempo_s','temperatura_C','potencia_solicitada_pct','etapa','tiempo_etapa_s']
if d[cols].isna().any().any() or (np.diff(d.tiempo_s) <= 0).any():
    raise ValueError('Revisar valores ausentes o tiempos repetidos.')
Ta = d.loc[d.etapa == 0, 'temperatura_C'].mean()
if not np.isfinite(Ta):
    raise ValueError('Se requiere una etapa base con etapa=0.')
print('Archivo:', archivo)
print('Temperatura base media: %.6f °C' % Ta)

# 1. Modelos individuales. T0 = primera lectura del escalón.
# Tinf = media de las últimas 100 muestras (aprox. 5 min).
# K = (Tinf - T0)/delta_u; ajustar tau minimizando sum((T-Tmodelo)^2).
# Ventana uniforme: los escalones 45 y 60 pueden no haber alcanzado equilibrio.
fig1, axes = plt.subplots(2, 2, figsize=(11, 7), constrained_layout=True)
resultados = []
prev_u = d.loc[d.etapa == 0, 'potencia_solicitada_pct'].iloc[-1]
for j, ax in zip(range(1,5), axes.flat):
    q = d[d.etapa == j]
    if q.empty:
        raise ValueError('Falta etapa %d' % j)
    t = q.tiempo_etapa_s.to_numpy(float)
    y = q.temperatura_C.to_numpy(float)
    u = q.potencia_solicitada_pct.iloc[0]
    du = (u-prev_u)/100
    T0 = y[0]; Tinf = np.mean(y[-100:]); K = (Tinf-T0)/du
    def local(tau):
        return T0 + K*du*(-np.expm1(-t/tau))
    tau = least_squares(lambda v: local(v[0])-y, [900.], bounds=(1., 50000.)).x[0]
    rmse = np.sqrt(np.mean((local(tau)-y)**2))
    resultados.append([j, prev_u, u, T0, Tinf, K, tau, rmse])
    print('Escalón %g -> %g %%: G(s) = %.4f / (%.4f s + 1)' % (prev_u,u,K,tau))
    ax.plot(t/60,y,label='Medida'); ax.plot(t/60,local(tau),'--',label='Ajuste')
    ax.set(title='%g → %g %%' % (prev_u,u), xlabel='Tiempo del escalón (min)',ylabel='Temperatura (°C)')
    ax.grid(alpha=.25); ax.legend()
    prev_u = u

r = pd.DataFrame(resultados,columns=['etapa','u_inicial_pct','u_final_pct','T0_C','Tfinal_media_C','K','tau_s','RMSE_C'])
# El promedio de parámetros es solo descriptivo, NO el ajuste global.
print('\nPromedio aritmético de parámetros locales (no utilizado en el control):')
print(r[['K','tau_s']].mean().to_string())

# 2. Ajuste GLOBAL: modelo térmico discreto exacto con ZOH.
# T[k] = a*T[k-1]+(1-a)*(Ta+K*u[k-1]), a = exp(-dt/tau).
# Se utiliza el tiempo real de cada muestra y el valor anterior de potencia.
def global_pred(t,u,K,tau):
    pred = np.empty(len(t)); pred[0] = Ta
    for i,a in enumerate(np.exp(-np.diff(t)/tau),1):
        pred[i] = a*pred[i-1]+(1-a)*(Ta+K*u[i-1])
    return pred

fig2, axes = plt.subplots(2,1,figsize=(11,7),constrained_layout=True)
for j,ax in zip([3,4],axes):
    q = d[d.etapa <= j]
    t = q.tiempo_s.to_numpy(float); y = q.temperatura_C.to_numpy(float)
    u = q.potencia_solicitada_pct.to_numpy(float)/100
    fit = least_squares(lambda v: global_pred(t,u,*v)-y,[41.,550.],bounds=([0.,1.],[200.,50000.]))
    K,tau = fit.x; yp = global_pred(t,u,K,tau)
    sse = np.sum((y-yp)**2); rmse = np.sqrt(sse/len(y)); R2 = 1-sse/np.sum((y-y.mean())**2)
    print('\nModelo GLOBAL 0-%g %% (%d muestras):' % (100*u.max(),len(y)))
    print('G(s) = %.4f / (%.4f s + 1)' % (K,tau))
    print('Entrada en %%: G(s) = %.8f / (%.4f s + 1)' % (K/100,tau))
    print('R2 = %.6f; RMSE = %.4f °C' % (R2,rmse))
    ax.plot(t/60,y,label='Temperatura experimental'); ax.plot(t/60,yp,'--',label='Modelo global')
    ax.set(title='Ajuste global 0-%g %%' % (100*u.max()),xlabel='Tiempo (min)',ylabel='Temperatura (°C)')
    ax.grid(alpha=.25); ax.legend()

# 3. Linealidad estática: regresión de medias finales (no prueba linealidad dinámica).
u_eq = np.r_[0,r.u_final_pct]; T_eq = np.r_[Ta,r.Tfinal_media_C]
m,b = np.polyfit(u_eq,T_eq,1); fit_eq = m*u_eq+b
R2eq = 1-np.sum((T_eq-fit_eq)**2)/np.sum((T_eq-T_eq.mean())**2)
print('\nRecta estática: T = %.6f*u(%%) + %.6f; R2 = %.6f' % (m,b,R2eq))
fig3, ax = plt.subplots(figsize=(8,5),constrained_layout=True)
ax.scatter(u_eq,T_eq,label='Medias finales'); ax.plot(u_eq,fit_eq,'--',label='Regresión lineal')
ax.set(xlabel='Potencia solicitada (%)',ylabel='Temperatura (°C)',title='Linealidad estática aproximada')
ax.grid(alpha=.25); ax.legend()
print('\nValores históricos usados en la optimización (referencia, no recalculados):')
print('0-45 %: K=40.9513, tau=553.3462 s; 0-60 %: K=41.4673, tau=599.418 s')
print('Las diferencias obedecen a la reconstrucción del ajuste y a la elección de ventanas.')
plt.show()

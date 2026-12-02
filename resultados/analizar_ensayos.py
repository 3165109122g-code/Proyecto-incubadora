from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "resultados" / "generados"
OUT.mkdir(exist_ok=True)
res = []
for f in sorted((ROOT / "datos" / "control").glob("*/*.csv")):
    d = pd.read_csv(f).sort_values("tiempo_s")
    t = d.tiempo_s.to_numpy(float)
    y = d.temperatura_C.to_numpy(float)
    ref = d.referencia_C.to_numpy(float)
    err = np.abs(ref-y)
    iae = float(np.sum((err[:-1]+err[1:])*np.diff(t)/2))
    res.append(dict(archivo=f.name, controlador=f.parent.name, muestras=len(d),
                    duracion_s=t[-1]-t[0], IAE_C_s=iae,
                    MAE_final_C=err[-100:].mean(),
                    temperatura_max_C=y.max(),
                    referencias_C=";".join(map(str,sorted(set(ref))))))
    fig, ax = plt.subplots(figsize=(10,4))
    ax.plot(t/60,y,label="Temperatura medida")
    ax.plot(t/60,ref,"--",label="Referencia")
    ax.set(xlabel="Tiempo (min)", ylabel="Temperatura (°C)",title=f.stem)
    ax.grid(alpha=.25); ax.legend(); fig.tight_layout()
    fig.savefig(OUT/(f.stem+".png"),dpi=140); plt.close(fig)
pd.DataFrame(res).to_csv(OUT/"metricas_descriptivas.csv",index=False)
print(f"{len(res)} ensayos procesados: {OUT}")

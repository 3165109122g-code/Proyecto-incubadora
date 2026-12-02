"""Reconstruccion del algoritmo original de sintonia PI (simulacion).
Dependencias: numpy, scipy, numba. Ejecutar en Spyder o Python.
Salida u en porcentaje, error en grados C; perturbacion hipotetica.
"""
import numpy as np
from scipy.optimize import differential_evolution
from numba import njit

models=np.array([[40.9513,553.35,0],[41.4673,599.42,0],[50.03,462.48,0],
                 [39.52,1639.04,0],[44.43,2236.72,0],[44.29,999.88,0],
                 [52.4283,494.876,24.516]])
refs=np.array([32.,37.,41.]); base=26.47319; dt=3.; n=2400
p=np.arange(101)/100; p=100*(p-np.sin(2*np.pi*p)/(2*np.pi))
bounds=np.interp((np.arange(100)+.5)/100,np.linspace(0,1,10001),
                 100*(np.linspace(0,1,10001)-np.sin(2*np.pi*np.linspace(0,1,10001))/(2*np.pi)))

@njit
def sim(kp,ki):
    stats=np.zeros((models.shape[0]*len(refs),6)); idx=0
    for j in range(models.shape[0]):
        K,tau,L=models[j]; a=np.exp(-dt/tau); delay=int(np.round(L/dt))
        for r in refs:
            y=base; yf=base; I=0.; hist=np.zeros(n); iae=0.; over=0.; fin=0.; settle=0.; rec=0.; tv=0.; prev=0.
            for i in range(n):
                yf=.8*yf+.2*(np.round(y*16)/16); e=r-yf; iae+=abs(r-y)*dt
                if i<1200:
                    over=max(over,y-r)
                    if abs(r-y)>.2: settle=(i+1)*dt
                else:
                    if abs(r-y)>.2: rec=(i+1-1200)*dt
                if i>=n-100: fin+=abs(r-y)/100
                v=kp*e+I; u=min(60.,max(0.,v)); level=np.searchsorted(bounds,u); actual=p[level]; hist[i]=actual; tv+=abs(actual-prev); prev=actual
                if (0<v<60) or (v>=60 and e<0) or (v<=0 and e>0): I+=ki*dt*e
                ud=hist[i-delay] if i>=delay else 0.
                disturbance=-5. if i>=1200 else 0.
                y=a*y+(1-a)*(base+K*ud/100+disturbance)
            stats[idx,:]=np.array([iae,over,fin,settle,rec,tv]); idx+=1
    return stats

def obj(z):
    s=sim(*z)
    return s[:,0].mean()+.35*s[:,0].max()+1000*s[:,1].max()+2000*s[:,2].max()+1.5*s[:,5].mean()

if __name__=='__main__':
    f=differential_evolution(obj,[(.5,40),(.0005,.15)],seed=7,popsize=8,maxiter=20,tol=.003)
    print('Resultado sin redondear:',f.x)
    print('J:',f.fun,'Evaluaciones:',f.nfev)
    print('Mensaje:',f.message)
    z=(round(f.x[0],1),round(f.x[1],3))
    print('Redondeado:',z,'J:',obj(z))
    print('PI implementado (22.9, 0.121), J:',obj((22.9,.121)))

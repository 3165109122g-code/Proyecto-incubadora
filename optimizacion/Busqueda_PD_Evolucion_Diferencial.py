"""Sintonia PD offline. Requiere numpy, scipy, numba. No conecta ESP32.
Mismos siete modelos y objetivo del PI/PID; derivada sobre medicion filtrada.
La compensacion usa temperatura ambiente conocida (hipotesis).
60 min en Ts/Recup puede significar que no entro en tolerancia.
"""
import numpy as np
from scipy.optimize import differential_evolution
from numba import njit
MODELOS=np.array([[40.9513,553.35,0],[41.4673,599.42,0],[50.03,462.48,0],[39.52,1639.04,0],[44.43,2236.72,0],[44.29,999.88,0],[52.4283,494.876,24.516]])
REFS=np.array([32.,37.,41.]); TA=26.47319; TS=3.; N=2400
TF=15.; ALPHA=TF/(TF+TS)
levels=np.arange(101)/100
POT=100*(levels-np.sin(2*np.pi*levels)/(2*np.pi))
x=np.linspace(0,1,10001)
BOUND=np.interp((np.arange(100)+.5)/100,x,100*(x-np.sin(2*np.pi*x)/(2*np.pi)))
@njit
def sim(kp,kd,comp=False,ta=TA,dist=-3.):
    stats=np.zeros((len(MODELOS)*len(REFS),6)); idx=0
    for K,tau,L in MODELOS:
        a=np.exp(-TS/tau); delay=int(np.round(L/TS))
        for r in REFS:
            y=ta; yf=ta; D=0.; hist=np.zeros(N)
            iae=0.; over=0.; fin=0.; settle=0.; rec=0.; tv=0.; prev=0.
            for i in range(N):
                old=yf; yf=.8*yf+.2*(np.round(y*16)/16); e=r-yf
                D=ALPHA*D-kd*(1-ALPHA)*(yf-old)/TS
                iae+=abs(r-y)*TS
                if i<1200:
                    over=max(over,y-r)
                    if abs(r-y)>.2: settle=(i+1)*TS
                else:
                    if abs(r-y)>.2: rec=(i+1-1200)*TS
                if i>=N-100: fin+=abs(r-y)/100
                bias=max(0.,(r-ta)/.409513) if comp else 0.
                v=kp*e+D+bias; u=min(60.,max(0.,v))
                actual=POT[np.searchsorted(BOUND,u)]
                hist[i]=actual; tv+=abs(actual-prev); prev=actual
                ud=hist[i-delay] if i>=delay else 0.
                disturbance=dist if i>=1200 else 0.
                y=a*y+(1-a)*(ta+K*ud/100+disturbance)
            stats[idx,:]=np.array([iae,over,fin,settle,rec,tv]); idx+=1
    return stats

def score(s):
    return s[:,0].mean()+.35*s[:,0].max()+1000*s[:,1].max()+2000*s[:,2].max()+1.5*s[:,5].mean()

def obj(z,comp=False):
    return score(sim(*z,comp))

def mostrar(nombre,z,comp=False,ta=TA,dist=-3.):
    s=sim(*z,comp,ta,dist)
    print(nombre, 'Kp,Kd:',z,'J:',score(s),flush=True)
    print('IAE medio:',s[:,0].mean(),'Sobreimpulso max C:',s[:,1].max(),'MAE final max C:',s[:,2].max(),'Ts max min:',s[:,3].max()/60,'Recup max min:',s[:,4].max()/60,'TV media:',s[:,5].mean(),flush=True)

if __name__=='__main__':
    # Mismo objetivo y escenarios que PID. Limite Kp ampliado por falta de I.
    # Comparacion: PD puro vs PD con prealimentacion estatica nominal.
    for comp in (False,True):
        print('\nCOMPENSACION:',comp,flush=True)
        for kp,kd in [(40.,150.),(60.,300.),(100.,450.),(150.,450.)]:
            mostrar('Candidato',(kp,kd),comp)
        # Polo ideal (sin filtros ni retardo): tau_cl=(tau+K*Kd)/(1+K*Kp).
        kp=40.; tau_cl=60.; kd=(tau_cl*(1+.409513*kp)-553.35)/.409513
        mostrar("Asignacion polo ideal",(kp,kd),comp)
        b=[(.5,150.),(1.,1500.)]
        f=differential_evolution(obj,b,args=(comp,),seed=7,popsize=10,maxiter=35,tol=.001,polish=False)
        print('Evaluaciones:',f.nfev,'Generaciones:',f.nit,'Mensaje:',f.message,flush=True)
        mostrar('Sin redondear',f.x,comp)
        z=(round(f.x[0],1),round(f.x[1],1))
        mostrar('Redondeado',z,comp)
        mostrar('Ambiente hipotetico 31.5 C',z,comp,31.5)
        mostrar('Sin perturbacion',z,comp,TA,0.)
        fijo=(33.2,551.9) if comp else (105.9,979.4)
        mostrar("Candidato fijo",fijo,comp)

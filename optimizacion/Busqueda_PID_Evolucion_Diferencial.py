"""Sintonia PID offline. Requiere numpy, scipy, numba. No conecta ESP32.
Mismos siete modelos y objetivo del PI; derivada sobre medicion filtrada.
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
def sim(kp,ki,kd,ta=TA,dist=-3.):
    stats=np.zeros((len(MODELOS)*len(REFS),6)); idx=0
    for K,tau,L in MODELOS:
        a=np.exp(-TS/tau); delay=int(np.round(L/TS))
        for r in REFS:
            y=ta; yf=ta; I=0.; D=0.; hist=np.zeros(N)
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
                v=kp*e+I+D; u=min(60.,max(0.,v))
                actual=POT[np.searchsorted(BOUND,u)]
                hist[i]=actual; tv+=abs(actual-prev); prev=actual
                if (0<v<60) or (v>=60 and e<0) or (v<=0 and e>0): I+=ki*TS*e
                ud=hist[i-delay] if i>=delay else 0.
                disturbance=dist if i>=1200 else 0.
                y=a*y+(1-a)*(ta+K*ud/100+disturbance)
            stats[idx,:]=np.array([iae,over,fin,settle,rec,tv]); idx+=1
    return stats

def obj(z):
    s=sim(*z)
    return s[:,0].mean()+.35*s[:,0].max()+1000*s[:,1].max()+2000*s[:,2].max()+1.5*s[:,5].mean()

def mostrar(nombre,z):
    s=sim(*z)
    print(nombre, 'ganancias:',z,'J:',obj(z))
    print('IAE medio:',s[:,0].mean(),'Sobreimpulso max C:',s[:,1].max(),'MAE final max C:',s[:,2].max(),'Ts max min:',s[:,3].max()/60,'Recup max min:',s[:,4].max()/60,'TV media:',s[:,5].mean())

if __name__=='__main__':
    # Kd positivo para distinguirlo del PI. Semilla fija; puede variar por version.
    b=[(.5,40),(.0005,.15),(1.,1000.)]
    f=differential_evolution(obj,b,seed=7,popsize=10,maxiter=45,tol=.001,polish=False,x0=[22.9,.121,1.])
    print('Evaluaciones:',f.nfev,'Generaciones:',f.nit,'Mensaje:',f.message)
    mostrar('PID sin redondear',f.x)
    z=(round(f.x[0],1),round(f.x[1],3),round(f.x[2],1))
    mostrar('PID redondeado',z)
    mostrar('PI implementado',(22.9,.121,0.))
    mostrar('PID seleccionado fijo',(33.5,.146,450.2))
    # Ziegler-Nichols por curva de reaccion: unidades de salida en %.
    Kloc=.524283; Tloc=494.876; L=24.516
    kp=1.2*Tloc/(Kloc*L)
    mostrar('PID Ziegler-Nichols',(kp,kp/(2*L),kp*L/2))
    # Asignacion de polos del modelo ideal sin filtro, como candidato analitico.
    K=.409513; tau=553.35; kd=150.; zeta=.85; ts_des=600.
    wn=4/(zeta*ts_des); A=tau+K*kd
    mostrar('PID polos ideal',((2*zeta*wn*A-1)/K,wn**2*A/K,kd))
    for nombre,z in [('PI',(22.9,.121,0.)),('PID',(33.5,.146,450.2))]:
        s=sim(*z,ta=31.5,dist=-3.)
        print('Comprobacion hipotetica Ta=31.5 C',nombre,'IAE medio:',s[:,0].mean(),
            'Sobreimpulso max:',s[:,1].max(),'MAE final max:',s[:,2].max())

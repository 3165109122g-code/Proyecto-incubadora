# -*- coding: utf-8 -*-
"""PI, PID y PD compensado de incubadora: COM3, 115200, control en ESP32 y registro cada 3 s.
Solo prototipo experimental sin pacientes. Proteccion termica independiente.
"""
import csv
import datetime as dt
import math
import pathlib
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from collections import deque
try:
    import serial
except ImportError:
    raise SystemExit('Falta pyserial: instala con pip install pyserial')

CAMPOS = ['tiempo_s','referencia_C','temperatura_C','temperatura_filtrada_C',
          'error_C','error_filtrado_C','potencia_solicitada_pct',
          'potencia_estimada_pct','nivel_dimmer','P_pct','I_pct','D_pct','FF_pct','ambiente_C',
          'ventilador_marca','frecuencia_Hz','estado','Kp','Ki','Kd','controlador']
MODOS = {'PI': (22.9, 0.121, 0.0), 'PID': (33.5, 0.146, 450.2), 'PD': (33.7, 0.0, 574.1)}
CARPETA = pathlib.Path.home() / 'Downloads'

class Aplicacion:
    def __init__(self, root):
        self.root = root
        root.title('THERMAL CONTROL | Incubadora experimental')
        root.geometry('1280x850'); root.minsize(1000,540)
        root.configure(bg='#0b1220')
        self.puerto = None
        self.archivo = self.writer = None
        self.buffer = bytearray()
        self.listo = self.iniciado = self.terminado = self.parando = False
        self.ultimo_ping = self.ultima_rx = self.stop_at = 0.0
        self.filas = 0
        self.hist = deque(maxlen=10000)
        self.fan_actual = False
        self.com = tk.StringVar(value='COM3')
        self.ref = tk.StringVar(value='37')
        self.modo = tk.StringVar(value='PID')
        self.modo_activo = None
        self.ack = False
        self.ganancias = tk.StringVar()
        self.ta = tk.StringVar(value='')
        self.estado = tk.StringVar(value='Sin conectar')
        self.medidas = tk.StringVar(value='Esperando mediciones')
        self.potencia = tk.StringVar(value='Potencia: --')
        self.tiempos = tk.StringVar(value='Tiempo: -- | Guardados: 0 | Ventilador: --')
        self.ruta = tk.StringVar(value='CSV: --')
        self.valores = [tk.StringVar(value='--') for _ in range(4)]
        self.ventana = tk.StringVar(value='Completo')
        style=ttk.Style(root); style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10),background='#0b1220',foreground='#dce7f5')
        style.configure('TFrame',background='#0b1220')
        style.configure('TLabel',background='#0b1220',foreground='#dce7f5')
        style.configure('TButton',background='#24354d',foreground='#e8f1fc',padding=(9,6),borderwidth=0)
        style.map('TButton',background=[('active','#344c6b'),('disabled','#172235')],foreground=[('disabled','#64748b')])
        style.configure('Accent.TButton',background='#087f82',foreground='white')
        style.map('Accent.TButton',background=[('active','#099a9e'),('disabled','#172235')])
        style.configure('Stop.TButton',background='#a32d43',foreground='white')
        style.map('Stop.TButton',background=[('active','#c43a53'),('disabled','#172235')])
        style.configure('TEntry',fieldbackground='#17263a',foreground='#f1f5f9',insertcolor='white',padding=5)
        style.configure('TCombobox',fieldbackground='#17263a',foreground='#f1f5f9',arrowcolor='#b9cbe1',padding=4)
        style.map('TCombobox',fieldbackground=[('readonly','#17263a')],foreground=[('readonly','#f1f5f9'),('disabled','#64748b')])
        root.option_add('*TCombobox*Listbox.background','#17263a'); root.option_add('*TCombobox*Listbox.foreground','#f1f5f9')
        panel=ttk.Frame(root,padding=14); panel.pack(fill='both',expand=True)
        head=ttk.Frame(panel); head.pack(fill='x')
        tk.Label(head,text='THERMAL / CONTROL',font=('Segoe UI',21,'bold'),bg='#0b1220',fg='#f1f5f9').pack(side='left')
        tk.Label(head,text='LABORATORIO  •  INCUBADORA',font=('Segoe UI',10),bg='#0b1220',fg='#8fa8c4').pack(side='left',padx=16)
        self.estado_label=tk.Label(head,textvariable=self.estado,font=('Segoe UI',10,'bold'),bg='#17263a',fg='#67e8f9',padx=12,pady=7,wraplength=410)
        self.estado_label.pack(side='right')
        barra=ttk.Frame(panel); barra.pack(fill='x',pady=(10,4))
        ttk.Label(barra,text='Puerto').pack(side='left')
        ttk.Entry(barra,textvariable=self.com,width=7).pack(side='left',padx=5)
        self.bcon=ttk.Button(barra,text='Conectar',command=self.conectar); self.bcon.pack(side='left')
        ttk.Label(barra,text='Controlador').pack(side='left',padx=(15,5))
        self.selector=ttk.Combobox(barra,textvariable=self.modo,values=list(MODOS),width=6,state='readonly'); self.selector.pack(side='left'); self.selector.bind('<<ComboboxSelected>>',self.actualizar_modo)
        ttk.Label(barra,textvariable=self.ganancias).pack(side='left',padx=10)
        ttk.Label(barra,text='Ambiente PD (°C)').pack(side='right',padx=4)
        self.entrada_ta=ttk.Entry(barra,textvariable=self.ta,width=7); self.entrada_ta.pack(side='right',padx=4)
        botones=ttk.Frame(panel); botones.pack(fill='x',pady=(4,10))
        ttk.Label(botones,text='Referencia (°C)').pack(side='left')
        ttk.Entry(botones,textvariable=self.ref,width=7).pack(side='left',padx=5)
        self.bin=ttk.Button(botones,text='INICIAR',style='Accent.TButton',command=self.iniciar,state='disabled'); self.bin.pack(side='left',padx=3)
        self.bref=ttk.Button(botones,text='Cambiar referencia',command=self.cambiar,state='disabled'); self.bref.pack(side='left',padx=3)
        self.bstop=ttk.Button(botones,text='DETENER',style='Stop.TButton',command=self.detener,state='disabled'); self.bstop.pack(side='left',padx=3)
        self.bfan=ttk.Button(botones,text='MARCAR VENTILADOR ON',command=self.marcar_fan,state='disabled'); self.bfan.pack(side='left',padx=3)
        self.bexport=ttk.Button(botones,text='Exportar gráfica PNG',command=self.exportar,state='disabled'); self.bexport.pack(side='right')
        cards=ttk.Frame(panel); cards.pack(fill='x',pady=(0,8))
        for i,(label,unit,color) in enumerate([('TEMPERATURA','°C','#5eead4'),('REFERENCIA','°C','#fbbf24'),('ERROR  ·  SP − T','°C','#fda4af'),('CONTROL SOLICITADO','%','#93c5fd')]):
            cards.columnconfigure(i,weight=1,uniform='cards')
            card=tk.Frame(cards,bg='#152338',padx=13,pady=7); card.grid(row=0,column=i,sticky='nsew',padx=(0 if i==0 else 5,0))
            tk.Label(card,text=label,bg='#152338',fg='#a7bdd5',font=('Segoe UI',10,'bold')).pack(anchor='w')
            val=tk.Frame(card,bg='#152338'); val.pack(anchor='w')
            tk.Label(val,textvariable=self.valores[i],bg='#152338',fg=color,font=('Segoe UI',24,'bold')).pack(side='left')
            tk.Label(val,text=unit,bg='#152338',fg='#a7bdd5',font=('Segoe UI',12)).pack(side='left',padx=6)
        ttk.Label(panel,textvariable=self.potencia,wraplength=1200).pack(anchor='w')
        ttk.Label(panel,textvariable=self.tiempos,wraplength=1200).pack(anchor='w',pady=(2,5))
        # Cabecera fija: el desplazamiento afecta solo las graficas y la bitacora.
        cuerpo=ttk.Frame(panel); cuerpo.pack(fill='both',expand=True)
        self.vista_scroll=tk.Canvas(cuerpo,bg='#0b1220',highlightthickness=0,
                                    borderwidth=0,yscrollincrement=20)
        scroll=ttk.Scrollbar(cuerpo,orient='vertical',command=self.vista_scroll.yview)
        scroll.pack(side='right',fill='y',padx=(5,0))
        self.vista_scroll.pack(side='left',fill='both',expand=True)
        self.vista_scroll.configure(yscrollcommand=scroll.set)
        self.contenido=ttk.Frame(self.vista_scroll)
        self.ventana_scroll=self.vista_scroll.create_window(0,0,window=self.contenido,anchor='nw')
        self.contenido.bind('<Configure>',self.ajustar_scroll)
        self.vista_scroll.bind('<Configure>',self.ajustar_scroll)
        root.bind('<MouseWheel>',self.rueda_scroll,add='+')
        root.bind('<Button-4>',self.rueda_scroll,add='+')
        root.bind('<Button-5>',self.rueda_scroll,add='+')
        chartbar=ttk.Frame(self.contenido); chartbar.pack(fill='x')
        ttk.Label(chartbar,text='RESPUESTA EN TIEMPO REAL  /  eje temporal común',font=('Segoe UI',10,'bold')).pack(side='left')
        ttk.Label(chartbar,text='Vista:').pack(side='right',padx=4)
        vista=ttk.Combobox(chartbar,textvariable=self.ventana,values=['Completo','Últimos 60 min','Últimos 15 min'],width=17,state='readonly'); vista.pack(side='right'); vista.bind('<<ComboboxSelected>>',lambda e:self.dibujar())
        self.graf=tk.Canvas(self.contenido,bg='#101c2e',highlightthickness=0,height=390); self.graf.pack(fill='both',expand=True,pady=(5,7)); self.graf.bind('<Configure>',lambda e:self.dibujar())
        ttk.Label(self.contenido,text='BITÁCORA SERIAL  /  mediciones cada 3 s',font=('Segoe UI',10,'bold')).pack(anchor='w')
        logs=ttk.Frame(self.contenido); logs.pack(fill='x',pady=(3,5))
        self.log=tk.Text(logs,height=8,wrap='none',font=('Consolas',9),state='disabled',bg='#101c2e',fg='#b9cbe1',relief='flat',padx=8,pady=5)
        sy=ttk.Scrollbar(logs,orient='vertical',command=self.log.yview); sx=ttk.Scrollbar(logs,orient='horizontal',command=self.log.xview)
        self.log.configure(yscrollcommand=sy.set,xscrollcommand=sx.set); self.log.grid(row=0,column=0,sticky='nsew'); sy.grid(row=0,column=1,sticky='ns'); sx.grid(row=1,column=0,sticky='ew'); logs.columnconfigure(0,weight=1)
        ttk.Label(self.contenido,textvariable=self.ruta,wraplength=1200).pack(anchor='w')
        tk.Label(self.contenido,text='Ventilador: marca manual, no acciona el motor.   •   Potencia estimada, no medida.   •   Prototipo sin pacientes; protección térmica independiente.',bg='#0b1220',fg='#8fa8c4',font=('Segoe UI',9)).pack(anchor='w')
        self.actualizar_modo()
        root.protocol('WM_DELETE_WINDOW',self.salir)
        root.after(100,self.actualizar)

    def ajustar_scroll(self,event=None):
        c=self.vista_scroll
        ancho=max(1,c.winfo_width())
        alto=max(c.winfo_height(),self.contenido.winfo_reqheight())
        if int(float(c.itemcget(self.ventana_scroll,'width') or 0))!=ancho or int(float(c.itemcget(self.ventana_scroll,'height') or 0))!=alto:
            c.itemconfigure(self.ventana_scroll,width=ancho,height=alto)
        c.configure(scrollregion=(0,0,ancho,alto))

    def rueda_scroll(self,event):
        # La rueda sobre la bitacora mantiene su desplazamiento propio.
        w=event.widget
        if isinstance(w,(tk.Text,ttk.Combobox,ttk.Scrollbar)):
            return
        while w is not None:
            if w in (self.contenido,self.vista_scroll):
                n=getattr(event,'num',None)
                delta=getattr(event,'delta',0)
                pasos=-3 if n==4 else 3 if n==5 else -max(1,abs(delta)//120)*3 if delta>0 else max(1,abs(delta)//120)*3 if delta<0 else 0
                if pasos: self.vista_scroll.yview_scroll(pasos,'units')
                return 'break'
            w=getattr(w,'master',None)

    def actualizar_modo(self,event=None):
        m=self.modo.get(); kp,ki,kd=MODOS[m]
        self.ganancias.set(f'{m}{"+FF" if m=="PD" else ""} | Kp={kp:g} | Ki={ki:g} | Kd={kd:g} | Ts=3 s')
        self.entrada_ta.configure(state='normal' if m=='PD' and not self.iniciado else 'disabled')

    def escribir(self,txt):
        self.log.configure(state='normal'); self.log.insert('end',str(txt)+'\n'); self.log.see('end');
        if int(self.log.index('end-1c').split('.')[0])>3000: self.log.delete('1.0','501.0')
        self.log.configure(state='disabled')

    def conectar(self):
        if self.puerto is not None: return
        try:
            # Desactivar señales antes de abrir para reducir reinicios a modo BOOT.
            p=serial.Serial(port=None,baudrate=115200,timeout=0,write_timeout=.5)
            p.dtr=False; p.rts=False; p.port=self.com.get().strip(); p.open()
            self.puerto=p
        except (OSError,serial.SerialException,ValueError) as exc:
            messagebox.showerror('Puerto',str(exc)); return
        self.bcon.configure(state='disabled'); self.bstop.configure(state='normal')
        self.estado.set('Conectado. Esperando LISTO del ESP32...')
        self.escribir('Si no aparece LISTO, presiona EN una vez, sin BOOT.')
        self.ultimo_ping=0

    def enviar(self,txt):
        if self.puerto is None: return False
        try:
            self.puerto.write((txt+'\n').encode('ascii')); return True
        except (OSError,serial.SerialException) as exc:
            self.perdida(exc); return False

    def leer_ref(self):
        try: r=float(self.ref.get().strip().replace(',','.'))
        except ValueError: r=math.nan
        if not math.isfinite(r) or not 32<=r<=41:
            messagebox.showerror('Referencia','Introduce una temperatura entre 32 y 41 °C.'); return None
        return r

    def iniciar(self):
        if not self.listo or self.iniciado or self.terminado: return
        r=self.leer_ref()
        if r is None: return
        m=self.modo.get(); ta=0.0
        if m=='PD':
            try: ta=float(self.ta.get().strip().replace(',','.'))
            except ValueError: ta=math.nan
            if not math.isfinite(ta) or not 0<=ta<=45:
                messagebox.showerror('Ambiente','Introduce la temperatura ambiente medida (0 a 45 °C).'); return
        if not messagebox.askyesno('Seguridad','¿Está verificado el corte térmico independiente, cerrado el montaje de red, apagado el ventilador y supervisado el prototipo sin pacientes?\n\nNo inicies si falta alguna protección.'): return
        try:
            CARPETA.mkdir(parents=True,exist_ok=True)
            path=CARPETA/('ensayo_'+m+'_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv')
            self.archivo=path.open('x',newline='',encoding='utf-8')
            self.writer=csv.writer(self.archivo); self.writer.writerow(CAMPOS); self.archivo.flush()
        except OSError as exc:
            self.cerrar_csv(); messagebox.showerror('CSV',str(exc)); return
        self.ruta.set('CSV: '+str(path))
        self.modo_activo=m; self.ack=False; self.filas=0; self.hist.clear(); self.dibujar(); self.bexport.configure(state='disabled')
        self.fan_actual=False; self.bfan.configure(text='MARCAR VENTILADOR ON')
        for valor in self.valores: valor.set('--')
        self.medidas.set('Esperando primera medición...'); self.potencia.set('Potencia: --'); self.tiempos.set('Tiempo: -- | Guardados: 0')
        self.selector.configure(state='disabled'); self.bstop.configure(state='normal')
        self.entrada_ta.configure(state='disabled')
        self.iniciado=True; self.ultima_rx=time.monotonic(); self.bin.configure(state='disabled')
        self.estado.set('START enviado; esperando confirmación...')
        cmd=f'START {m} {r:.3f}'+(f' {ta:.3f}' if m=='PD' else '')
        self.escribir(cmd); self.enviar(cmd)

    def cambiar(self):
        if not self.iniciado or self.parando or self.terminado: return
        r=self.leer_ref()
        if r is not None and self.enviar(f'REF {r:.3f}'):
            self.escribir(f'Referencia solicitada: {r:.3f} °C; esperando ACK.')

    def marcar_fan(self):
        if self.iniciado and not self.parando and not self.terminado:
            self.enviar('FAN '+('0' if self.fan_actual else '1'))

    def cerrar_csv(self):
        if self.archivo is not None:
            try: self.archivo.close()
            except OSError as exc: self.escribir('Error al cerrar CSV: '+str(exc))
        self.archivo=self.writer=None

    def deshabilitar(self):
        for b in (self.bin,self.bref,self.bfan): b.configure(state='disabled')

    def detener(self):
        if self.puerto is None or self.terminado or self.parando: return
        self.parando=True; self.stop_at=time.monotonic(); self.deshabilitar()
        self.estado.set('STOP solicitado. Verifica apagado físico.')
        self.escribir('STOP enviado.')
        self.enviar('STOP')

    def perdida(self,exc):
        self.escribir('ERROR COMUNICACIÓN: '+str(exc)); self.estado.set('Comunicación perdida. Verifica apagado físico.')
        self.terminado=True; self.listo=False; self.deshabilitar(); self.bstop.configure(state='disabled'); self.cerrar_csv()
        if self.puerto is not None:
            try: self.puerto.close()
            except OSError: pass
        self.puerto=None

    def procesar(self,linea):
        if linea.startswith('#'):
            self.escribir(linea)
            if linea=='# LISTO,UNIFICADO_V1':
                if self.iniciado and not self.terminado:
                    self.escribir('ALERTA: reinicio durante el control.'); self.detener()
                elif not self.terminado and not self.parando:
                    self.listo=True; self.bin.configure(state='normal'); self.estado.set('ESP32 listo. Selecciona controlador y referencia.')
            elif linea in ('# LISTO,PI','# LISTO,PID','# LISTO,PD'):
                self.estado.set('Firmware anterior detectado. Carga Control_Unificado.ino.')
                self.listo=False; self.bin.configure(state='disabled')
            elif linea=='# ESTADO,CONTROL' and not self.iniciado:
                self.escribir('Control activo sin sesión local: solicitando STOP por seguridad.'); self.detener()
            elif linea=='# ESTADO,FALLO':
                self.listo=False; self.bin.configure(state='disabled'); self.estado.set('Fallo del ESP32. Revisa el montaje y reinicia.')
            elif linea.startswith('# ACK,START,') and self.iniciado and not self.parando and not self.terminado:
                if linea.split(',')[2]!=self.modo_activo:
                    self.escribir('ERROR: controlador confirmado distinto del solicitado.'); self.detener(); return
                self.ack=True
                self.estado.set(self.modo_activo+(' con prealimentación' if self.modo_activo=='PD' else '')+' activo')
                self.bref.configure(state='normal'); self.bfan.configure(state='normal')
            elif linea.startswith('# ACK,FAN,') and self.iniciado:
                self.fan_actual=linea.endswith(',1')
                self.bfan.configure(text='MARCAR VENTILADOR OFF' if self.fan_actual else 'MARCAR VENTILADOR ON')
            elif linea.startswith('# FIN,'):
                motivo=linea.split(',',1)[1]
                normal=motivo=='STOP_USUARIO' and self.parando and not self.terminado
                self.estado.set('Finalizado: '+motivo+' | comprueba bombillo apagado')
                self.iniciado=False; self.ack=False; self.parando=False; self.deshabilitar(); self.cerrar_csv()
                self.listo=normal; self.terminado=not normal
                self.bstop.configure(state='disabled')
                if self.hist: self.bexport.configure(state='normal')
                if normal:
                    self.selector.configure(state='readonly'); self.actualizar_modo(); self.bin.configure(state='normal')
                    self.escribir('Ensayo guardado. Apaga el ventilador físicamente, verifica bombillo apagado y selecciona el siguiente controlador.')
                else:
                    self.escribir('Revisa la causa del fallo. Reinicia ESP32 y vuelve a abrir esta interfaz.')
            elif linea.startswith('# ALERTA,'):
                self.estado.set('ALERTA: verifica apagado físico inmediatamente.')
                self.terminado=True; self.listo=False; self.deshabilitar(); self.cerrar_csv()
            elif linea.startswith('# RECHAZADO,START'):
                self.detener()
            return
        if not linea.startswith('DATA,'):
            if linea: self.escribir('Mensaje: '+linea)
            return
        campos=linea.split(',')[1:]
        if not self.iniciado or self.terminado or not self.ack: return
        if len(campos)!=21 or campos[17]!='CONTROL':
            self.escribir('Trama inválida: '+linea); return
        m=campos[0]; p=campos[1:]
        try:
            vals=[float(v) for v in p[:16]]; gains=tuple(float(v) for v in p[17:])
            if not all(math.isfinite(v) for v in vals+list(gains)): return
            t,r,y,yf,e,ef,u,uest,nivel,prop,integ,deriv,ff,ta,fan,hz=vals
        except ValueError: return
        if m!=self.modo_activo or any(abs(a-b)>0.00051 for a,b in zip(gains,MODOS[self.modo_activo])):
            self.escribir('ERROR: modo o ganancias no coinciden.'); self.detener(); return
        self.ultima_rx=time.monotonic()
        if self.writer is not None:
            try:
                if m!='PD': p[13]='' # Ta no se utiliza ni se ha medido para este modo.
                self.writer.writerow(p+[m]); self.archivo.flush(); self.filas+=1
            except OSError as exc:
                self.escribir('ERROR CSV: '+str(exc)); self.detener(); self.cerrar_csv(); return
        self.medidas.set(f'Referencia: {r:.2f} °C | Temperatura: {y:.3f} °C | Filtrada: {yf:.3f} °C | Error: {e:+.3f} °C')
        self.potencia.set(f'Potencia solicitada: {u:.2f}% | Estimada: {uest:.2f}% | Dimmer: {nivel:.0f} | P: {prop:.2f}% | I: {integ:.2f}% | D: {deriv:.2f}% | FF: {ff:.2f}%'+(f' | Ta: {ta:.2f} °C' if m=='PD' else ''))
        self.tiempos.set(f'Tiempo: {t:.1f} s ({t/60:.2f} min) | Guardados: {self.filas} | Ventilador (marca): {"ON" if fan else "OFF"} | Red: {hz:.0f} Hz')
        self.escribir(f'{m} | t={t:.1f} s | SP={r:.2f} | T={y:.3f} | Tf={yf:.3f} | e={e:+.3f} | ef={ef:+.3f} | u={u:.2f}% | est={uest:.2f}% | nivel={nivel:.0f} | P={prop:.2f} | I={integ:.2f} | D={deriv:.2f} | FF={ff:.2f} | FAN={fan:.0f} | Hz={hz:.0f}'+(f' | Ta={ta:.2f}' if m=='PD' else ''))
        self.hist.append((t,r,y,e,u,uest,fan))
        for v,txt in zip(self.valores,(f'{y:.3f}',f'{r:.2f}',f'{e:+.3f}',f'{u:.2f}')): v.set(txt)
        self.dibujar()

    def dibujar(self):
        c=self.graf; c.delete('all'); w=c.winfo_width(); h=c.winfo_height()
        if w<150 or h<180: return
        fin=max(60,self.hist[-1][0]) if self.hist else 60
        ventana={'Completo':fin,'Últimos 60 min':3600,'Últimos 15 min':900}[self.ventana.get()]
        ini=max(0,fin-ventana); pts=[v for v in self.hist if v[0]>=ini]
        left,right=61,w-18; altura=(h-12)/3
        series=[('01  TEMPERATURA / REFERENCIA (°C)',[(2,'#5eead4','Medida',False),(1,'#fbbf24','Referencia',True)]),('02  ERROR DE SEGUIMIENTO (°C)',[(3,'#fda4af','Referencia − medida',False)]),('03  SEÑAL DE CONTROL (%)',[(4,'#93c5fd','Solicitada',False),(5,'#c4b5fd','Estimada',True)])]
        X=lambda t:left+(t-ini)/(fin-ini)*(right-left)
        for i,(titulo,lineas) in enumerate(series):
            offset=i*altura+4; top=offset+24; bottom=offset+altura-20
            if i==0:
                valores=[v[j] for v in pts for j in (1,2)] or [26,41]
                ymin=math.floor(min(valores)-.5); ymax=math.ceil(max(valores)+.5)
            elif i==1:
                lim=max([.3]+[abs(v[3]) for v in pts]); ymin,ymax=-lim*1.1,lim*1.1
            else: ymin,ymax=0,60
            Y=lambda v:bottom-(v-ymin)/(ymax-ymin)*(bottom-top)
            c.create_text(12,offset+10,text=titulo,anchor='w',fill='#dce7f5',font=('Segoe UI',9,'bold'))
            pos=right
            for _,color,label,_ in reversed(lineas):
                c.create_text(pos,offset+10,text=label,anchor='e',fill=color,font=('Segoe UI',9)); pos-=max(82,len(label)*7+16)
            c.create_rectangle(left,top,right,bottom,fill='#132239',outline='')
            comienzo=None
            for v in pts:
                if v[6] and comienzo is None: comienzo=v[0]
                elif not v[6] and comienzo is not None:
                    c.create_rectangle(X(comienzo),top,X(v[0]),bottom,fill='#3c3049',outline=''); comienzo=None
            if comienzo is not None: c.create_rectangle(X(comienzo),top,X(pts[-1][0]),bottom,fill='#3c3049',outline='')
            for j in range(5):
                val=ymin+(ymax-ymin)*j/4; yy=Y(val); c.create_line(left,yy,right,yy,fill='#30435b'); c.create_text(left-7,yy,text=f'{val:.1f}',anchor='e',fill='#a6b9d1',font=('Segoe UI',8))
            for j in range(6):
                t=ini+(fin-ini)*j/5; xx=X(t); c.create_line(xx,top,xx,bottom,fill='#253850'); c.create_text(xx,bottom+9,text=f'{t/60:.1f}',fill='#a6b9d1',font=('Segoe UI',8))
            if i==1:
                c.create_line(left,Y(0),right,Y(0),fill='#91a4bd',dash=(3,3))
            for col,color,label,step in lineas:
                coords=[]
                for j,v in enumerate(pts):
                    if step and j: coords.extend((X(v[0]),Y(pts[j-1][col])))
                    coords.extend((X(v[0]),Y(v[col])))
                if len(coords)>=4: c.create_line(*coords,fill=color,width=2,dash=(5,3) if step else ())
                elif coords: c.create_oval(coords[0]-2,coords[1]-2,coords[0]+2,coords[1]+2,fill=color,outline='')
        c.create_text(right,h-3,text='Tiempo (min)  •  sombreado: ventilador marcado ON',anchor='se',fill='#a6b9d1',font=('Segoe UI',8))

    def exportar(self):
        if self.iniciado or self.parando: messagebox.showinfo('Exportar','Detén el ensayo antes de exportar.'); return
        if not self.hist: messagebox.showinfo('Exportar','Todavía no hay mediciones.'); return
        try:
            from matplotlib.figure import Figure
        except ImportError:
            messagebox.showerror('Exportar','Instala matplotlib en tu entorno de Spyder para exportar PNG.'); return
        path=filedialog.asksaveasfilename(title='Guardar gráficas del ensayo',defaultextension='.png',filetypes=[('PNG','*.png')],initialfile='respuesta_'+str(self.modo_activo)+'.png',initialdir=str(CARPETA))
        if not path: return
        try:
            datos=list(self.hist); t=[v[0]/60 for v in datos]; fig=Figure(figsize=(12,8),constrained_layout=True); axes=fig.subplots(3,1,sharex=True)
            for ax,indices,labels,ylabel in zip(axes,[(2,1),(3,),(4,5)],[('Medida','Referencia'),('Error',),('Solicitada','Estimada')],['Temperatura (°C)','Error (°C)','Control (%)']):
                for j,label in zip(indices,labels): ax.plot(t,[v[j] for v in datos],label=label,drawstyle='steps-post' if j in (1,5) else 'default',linestyle='--' if j in (1,5) else '-')
                inicio=None
                for k,v in enumerate(datos):
                    if v[6] and inicio is None: inicio=t[k]
                    if not v[6] and inicio is not None: ax.axvspan(inicio,t[k],alpha=.15,color='gray'); inicio=None
                if inicio is not None: ax.axvspan(inicio,t[-1],alpha=.15,color='gray')
                ax.set_ylabel(ylabel); ax.grid(alpha=.25); ax.legend(loc='best')
            axes[1].axhline(0,color='gray',linestyle=':'); axes[2].set_ylim(0,60); axes[2].set_xlabel('Tiempo (min)'); fig.suptitle('Incubadora | '+str(self.modo_activo)+' | respuesta experimental (gris: ventilador marcado ON)'); fig.savefig(path,dpi=180)
            self.escribir('Gráficas guardadas: '+path)
        except Exception as exc: messagebox.showerror('Exportar',str(exc))

    def actualizar(self):
        now=time.monotonic()
        if self.puerto is not None:
            if not self.terminado and not self.parando and now-self.ultimo_ping>=2:
                self.ultimo_ping=now
                if self.iniciado: self.enviar('PING')
                elif not self.listo: self.enviar('STATUS')
            if self.puerto is not None:
                try:
                    n=self.puerto.in_waiting
                    if n: self.buffer.extend(self.puerto.read(n))
                    if len(self.buffer)>65536:
                        self.buffer.clear(); self.escribir('Buffer excedido.'); self.detener()
                    while b'\n' in self.buffer:
                        raw,_,rest=self.buffer.partition(b'\n'); self.buffer=bytearray(rest)
                        self.procesar(raw.decode('utf-8',errors='replace').strip())
                except (OSError,serial.SerialException) as exc: self.perdida(exc)
        if self.iniciado and not self.terminado and not self.parando and now-self.ultima_rx>10:
            self.escribir('Sin mediciones durante 10 s. STOP por seguridad.'); self.detener()
        if self.parando and not self.terminado and now-self.stop_at>5:
            # No seguir enviando PING: firmware apaga por watchdog si STOP no llegó.
            self.terminado=True; self.listo=False; self.parando=False; self.cerrar_csv(); self.bstop.configure(state='disabled')
            self.estado.set('STOP sin confirmación. Verifica apagado físico; PING suspendido.')
        self.root.after(100,self.actualizar)

    def salir(self):
        if self.iniciado and not self.terminado:
            self.detener()
            messagebox.showinfo('Verificación','Verifica que el bombillo se haya apagado antes de cerrar. Si sigue encendido, corta la alimentación del calefactor de forma segura.')
        if self.puerto is not None:
            try: self.puerto.close()
            except OSError: pass
        self.cerrar_csv(); self.root.destroy()

if __name__=='__main__':
    root=tk.Tk(); Aplicacion(root); root.mainloop()

/* PI / PID / PD+FF experimental - ESP32 Dev Module, RobotDyn, DS18B20.
   Misma curva LINEAR compensada del ensayo que funciono.
   Solo para prototipo sin pacientes, supervisado, con corte termico independiente.
   Protocolo: STATUS, PING, START PI 37, START PID 37, START PD 37 28, REF 32..41, FAN 0/1 (marca manual), STOP.
   El monitor serial permite diagnostico en reposo; Spyder mantiene PING.
*/
#include <Arduino.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <rbdimmerESP32.h>
#include <math.h>
#include <stdlib.h>

#define PIN_SENSOR 27
#define PIN_ZERO_CROSS 26
#define PIN_DIMMER 25
#define FASE_AC 0
const unsigned long TS_MS = 3000UL, HEARTBEAT_MS = 12000UL;
const unsigned long MAX_ENSAYO_MS = 8UL*60UL*60UL*1000UL;
const float UMAX = 60.0f;
struct Sintonizacion { const char *nombre; float kp, ki, kd; bool ff; };
const Sintonizacion MODOS[] = {
  {"PI", 22.9f, 0.121f, 0.0f, false},
  {"PID", 33.5f, 0.146f, 450.2f, false},
  {"PD", 33.7f, 0.0f, 574.1f, true}
};
const Sintonizacion *modo = &MODOS[1];
const float K_PLANTA = 0.409513f; // grados C por punto porcentual nominal
const float TF_D = 15.0f, TS_S = TS_MS/1000.0f;
const float ALPHA_D = TF_D/(TF_D+TS_S);
const float CORTE_AIRE_C = 55.0f; // respaldo software, no corte independiente
OneWire oneWire(PIN_SENSOR);
DallasTemperature sensor(&oneWire);
rbdimmer_channel_t *dimmer = nullptr;
enum Estado {REPOSO, CONTROL, FIN, FALLO};
Estado estado = REPOSO;
String comando;
bool dimmerActivo = false, primerCiclo = true, fan = false;
uint8_t nivelAplicado = 0;
float referencia = 37.0f, filtrada = NAN, ambiente = 0, integral = 0, derivada = 0, ultimaT = NAN;
unsigned long inicio = 0, ultimaMuestra = 0, ultimoPing = 0, ultimoDiag = 0;

bool frecuenciaOK() {
  uint16_t hz = rbdimmer_get_frequency(FASE_AC);
  return hz >= 55 && hz <= 65;
}
float potenciaModeloDesdeNivel(float nivelPct) {
  float x = constrain(nivelPct/100.0f,0.0f,1.0f);
  return 100.0f*(x-sinf(2.0f*PI*x)/(2.0f*PI));
}
uint8_t nivelParaPotencia(float pct) {
  if(pct <= 0) return 0;
  float lo=0, hi=100;
  for(uint8_t i=0;i<24;i++) {
    float m=(lo+hi)*0.5f;
    if(potenciaModeloDesdeNivel(m)<pct) lo=m; else hi=m;
  }
  int n=constrain((int)lroundf((lo+hi)*0.5f),0,100);
  while(n>0 && potenciaModeloDesdeNivel(n)>UMAX) --n;
  return (uint8_t)n;
}
// Intentar ambas operaciones aun si una falla.
bool apagar() {
  bool ok=true;
  if(dimmer!=nullptr) {
    if(rbdimmer_set_level(dimmer,0)!=RBDIMMER_OK) ok=false;
    if(rbdimmer_set_active(dimmer,false)!=RBDIMMER_OK) ok=false;
  }
  nivelAplicado=0; dimmerActivo=false;
  return ok;
}
void terminar(const char *motivo,bool fallo) {
  bool ok=apagar();
  estado=(fallo||!ok)?FALLO:FIN;
  Serial.printf("# FIN,%s\n",ok?motivo:"ERROR_APAGADO");
  if(!ok) Serial.println("# ALERTA,APAGADO_NO_CONFIRMADO_VERIFIQUE_FISICAMENTE");
}
bool fijarPotencia(float pct) {
  if(!dimmer || !frecuenciaOK() || !isfinite(pct)) return false;
  uint8_t n=nivelParaPotencia(constrain(pct,0.0f,UMAX));
  if(n==0) return dimmerActivo?apagar():true;
  // IMPORTANTE: primero activar y luego fijar nivel, igual al ensayo exitoso.
  if(!dimmerActivo) {
    if(rbdimmer_set_active(dimmer,true)!=RBDIMMER_OK) return false;
    dimmerActivo=true;
  }
  if(n!=nivelAplicado) {
    if(rbdimmer_set_level(dimmer,n)!=RBDIMMER_OK) return false;
    nivelAplicado=n;
  }
  return true;
}
bool temperaturaValida(float t) {
  return isfinite(t) && t!=DEVICE_DISCONNECTED_C && t>=-20 && t<=125;
}
bool parseRef(String s,float &r) {
  s.trim(); if(!s.length()) return false;
  const char *p=s.c_str(); char *end=nullptr;
  float n=strtof(p,&end);
  if(end==p || *end!='\0' || !isfinite(n) || n<32.0f || n>41.0f) return false;
  r=n; return true;
}
void procesar(String s) {
  s.trim(); s.toUpperCase();
  if(s=="PING") { ultimoPing=millis(); return; }
  if(s=="STATUS") {
    if(estado==REPOSO || estado==FIN) Serial.println("# LISTO,UNIFICADO_V1");
    else Serial.printf("# ESTADO,%s\n",estado==CONTROL?"CONTROL":estado==FIN?"FIN":"FALLO");
    return;
  }
  if(s=="STOP") {
    if(estado==FALLO) {
      if(!apagar()) Serial.println("# ALERTA,APAGADO_NO_CONFIRMADO_VERIFIQUE_FISICAMENTE");
      else Serial.println("# FIN,FALLO_REINICIE_ESP32");
    } else terminar("STOP_USUARIO",false);
    return;
  }
  if(s.startsWith("START ")) {
    if(estado!=REPOSO && estado!=FIN) { Serial.println("# RECHAZADO,START,ESTADO_NO_PERMITIDO"); return; }
    String args=s.substring(6); args.trim();
    int sep=args.indexOf(' ');
    if(sep<0) { Serial.println("# RECHAZADO,START,MODO_INVALIDO"); return; }
    String nombre=args.substring(0,sep);
    const Sintonizacion *nuevo=nullptr;
    for(const auto &m : MODOS) if(nombre==m.nombre) nuevo=&m;
    if(!nuevo) { Serial.println("# RECHAZADO,START,MODO_INVALIDO"); return; }
    args=args.substring(sep+1); args.trim();
    float r, ta=0.0f;
    if(nuevo->ff) {
      sep=args.indexOf(' ');
      if(sep<0 || !parseRef(args.substring(0,sep),r)) { Serial.println("# RECHAZADO,START,REFERENCIA_INVALIDA"); return; }
      String campo=args.substring(sep+1); campo.trim();
      const char *q=campo.c_str(); char *fin=nullptr;
      ta=strtof(q,&fin);
      if(fin==q || *fin!='\0' || !isfinite(ta) || ta<0.0f || ta>45.0f) { Serial.println("# RECHAZADO,START,AMBIENTE_INVALIDO"); return; }
    } else if(!parseRef(args,r)) { Serial.println("# RECHAZADO,START,REFERENCIA_INVALIDA"); return; }
    if(!frecuenciaOK()) { terminar("ERROR_CRUCE_CERO",true); return; }
    if(!apagar()) { terminar("ERROR_DIMMER",true); return; }
    modo=nuevo; referencia=r; ambiente=ta; integral=0; derivada=0; filtrada=NAN; primerCiclo=true; fan=false;
    inicio=millis(); ultimoPing=inicio; ultimaMuestra=inicio-TS_MS;
    estado=CONTROL;
    Serial.printf("# ACK,START,%s,%.3f,%.3f\n",modo->nombre,referencia,ambiente);
    return;
  }
  if(s.startsWith("REF ")) {
    float r;
    if(estado!=CONTROL || !parseRef(s.substring(4),r)) { Serial.println("# RECHAZADO,REF"); return; }
    referencia=r; // recalcular la prealimentacion en el siguiente muestreo
    Serial.printf("# ACK,REF,%.2f\n",referencia); return;
  }
  if(s=="FAN 0" || s=="FAN 1") {
    if(estado!=CONTROL) { Serial.println("# RECHAZADO,FAN"); return; }
    fan=s=="FAN 1"; // solo marca; no acciona ventilador
    Serial.printf("# ACK,FAN,%d\n",fan?1:0); return;
  }
  if(s.length()) Serial.println("# RECHAZADO,COMANDO");
}
void leerSerie() {
  static bool overflow=false;
  while(Serial.available()>0) {
    char c=(char)Serial.read();
    if(c=='\r'||c=='\n') {
      if(!overflow && comando.length()) procesar(comando);
      comando=""; overflow=false;
    } else if(!overflow) {
      if(comando.length()<60) comando+=c; else overflow=true;
    }
  }
}
void setup() {
  pinMode(PIN_DIMMER,OUTPUT); digitalWrite(PIN_DIMMER,LOW);
  Serial.begin(115200);
  sensor.begin(); sensor.setResolution(12);
  bool ok=sensor.getDeviceCount()>0;
  if(rbdimmer_init()!=RBDIMMER_OK) ok=false;
  if(ok && rbdimmer_register_zero_cross(PIN_ZERO_CROSS,FASE_AC,0)!=RBDIMMER_OK) ok=false;
  if(ok) {
    rbdimmer_config_t config={.gpio_pin=PIN_DIMMER,.phase=FASE_AC,.initial_level=0,.curve_type=RBDIMMER_CURVE_LINEAR};
    if(rbdimmer_create_channel(&config,&dimmer)!=RBDIMMER_OK) ok=false;
  }
  if(!apagar()) ok=false;
  if(!ok) { terminar("ERROR_INICIAL_SENSOR_O_DIMMER",true); return; }
  Serial.println("# LISTO,UNIFICADO_V1");
  Serial.println("# MODOS,PI,PID,PD_CON_FF,TS=3s,UMAX=60%,LINEAR_COMPENSADA");
  Serial.println("# DATA,controlador,tiempo_s,referencia_C,temperatura_C,temperatura_filtrada_C,error_C,error_filtrado_C,potencia_solicitada_pct,potencia_estimada_pct,nivel_dimmer,P_pct,I_pct,D_pct,FF_pct,ambiente_C,ventilador_marca,frecuencia_Hz,estado,Kp,Ki,Kd");
}
void loop() {
  leerSerie();
  unsigned long ahora=millis();
  if(estado!=CONTROL) {
    if((estado==REPOSO || estado==FIN) && ahora-ultimoDiag>=TS_MS) {
      ultimoDiag=ahora;
      sensor.requestTemperatures(); float t=sensor.getTempCByIndex(0);
      if(temperaturaValida(t)) Serial.printf("# DIAG,REPOSO,T=%.3f C,ZC=%u Hz,NIVEL=0\n",t,(unsigned)rbdimmer_get_frequency(FASE_AC));
      else Serial.println("# DIAG,REPOSO,ERROR_SENSOR");
    }
    delay(5); return;
  }
  if(ahora-ultimoPing>HEARTBEAT_MS) { terminar("SIN_COMUNICACION",true); return; }
  if(ahora-inicio>=MAX_ENSAYO_MS) { terminar("MAX_TIEMPO",true); return; }
  if(!frecuenciaOK()) { terminar("PERDIDA_CRUCE_CERO",true); return; }
  if(ahora-ultimaMuestra<TS_MS) { delay(5); return; }
  unsigned long intervalo=ahora-ultimaMuestra;
  ultimaMuestra=ahora;
  if(!primerCiclo && intervalo>2*TS_MS) { terminar("MUESTREO_ATRASADO",true); return; }
  sensor.requestTemperatures();
  float t=sensor.getTempCByIndex(0);
  // Atiende STOP/REF/PING que hayan llegado durante la conversion (hasta 750 ms).
  leerSerie(); if(estado!=CONTROL) return;
  if(millis()-ultimoPing>HEARTBEAT_MS) { terminar("SIN_COMUNICACION",true); return; }
  if(!temperaturaValida(t)) { terminar("ERROR_SENSOR",true); return; }
  if(t>=CORTE_AIRE_C) { terminar("CORTE_TEMPERATURA_AIRE",true); return; }
  ultimaT=t;
  // Derivada de la medicion (no de la referencia), con filtro de 15 s.
  // Inicializar sin salto derivativo. Al cambiar REF se conserva el estado.
  float anterior=primerCiclo?t:filtrada;
  filtrada=primerCiclo?t:0.8f*filtrada+0.2f*t;
  derivada=primerCiclo?0.0f:ALPHA_D*derivada-modo->kd*(filtrada-anterior)/(TF_D+TS_S);
  primerCiclo=false;
  float error=referencia-filtrada, p=modo->kp*error, iUsada=integral;
  float ff=modo->ff?fmaxf(0.0f,(referencia-ambiente)/K_PLANTA):0.0f;
  float v=p+iUsada+derivada+ff, u=constrain(v,0.0f,UMAX);
  if(!fijarPotencia(u)) { terminar("ERROR_DIMMER_O_ZC",true); return; }
  // Anti-windup condicional, misma ecuacion que PI/PID anteriores.
  if(modo->ki>0 && ((v>0 && v<UMAX)||(v>=UMAX && error<0)||(v<=0 && error>0))) {
    integral+=modo->ki*TS_S*error;
  }
  Serial.printf("DATA,%s,%.2f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%.3f,%u,%.3f,%.3f,%.3f,%.3f,%.3f,%d,%u,CONTROL,%.3f,%.3f,%.3f\n",
    modo->nombre,(millis()-inicio)/1000.0f,referencia,t,filtrada,referencia-t,error,u,
    potenciaModeloDesdeNivel(nivelAplicado),(unsigned)nivelAplicado,p,iUsada,derivada,ff,ambiente,fan?1:0,
    (unsigned)rbdimmer_get_frequency(FASE_AC),modo->kp,modo->ki,modo->kd);
}

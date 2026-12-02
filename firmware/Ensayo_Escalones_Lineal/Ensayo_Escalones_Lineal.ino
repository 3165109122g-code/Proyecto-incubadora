/*
  INCUBADORA: IDENTIFICACION POR ESCALONES, CURVA LINEAR CON COMPENSACION
  ESP32 DevKit V1 / ESP-WROOM-32
  DS18B20: DATA GPIO27, resistencia 4.7k a 3V3
  RobotDyn: Z-C GPIO26, PSM GPIO25, GND comun en lado de control
  Librerias: OneWire, DallasTemperature, rbdimmerESP32

  PROTOCOLO: START -> BASE 60 s -> 15% -> NEXT -> 30% -> NEXT -> 45% -> NEXT -> 60% -> NEXT -> 75%
  Otro NEXT al terminar 75% detiene el ensayo.
  Limite fijo de consigna: 75%.
  Cada cambio se ordena manualmente despues de estabilizar.
  PING periodico de Spyder; STOP inmediato desde la GUI.

  IMPORTANTE: Fusible electrico NO reemplaza proteccion termica
  independiente, corte bipolar / puesta a tierra donde corresponda,
  montaje cerrado de red AC ni supervision. No energizar el calefactor
  sin proteccion termica independiente ya instalada y comprobada.

  La potencia solicitada es una CONSIGNA: no mide vatios reales.
  No es controlador PID: realiza pruebas a lazo abierto.
*/
#include <Arduino.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <rbdimmerESP32.h>
#include <math.h>

#define PIN_SENSOR 27
#define PIN_ZERO_CROSS 26
#define PIN_DIMMER 25
#define FASE_AC 0

const unsigned long MUESTREO_MS       = 3000UL;
const unsigned long BASE_MS           = 60000UL;
const unsigned long HEARTBEAT_MS      = 12000UL;
const unsigned long MAX_ETAPA_MS      = 90UL * 60UL * 1000UL;
const unsigned long MAX_ENSAYO_MS     = 8UL * 60UL * 60UL * 1000UL;
const float CORTE_AIRE_C              = 77.0f; // RESPALDO SOFTWARE, NO SEGURIDAD TERMICA
const uint8_t NIVELES[]               = {15, 30, 45, 60, 75};
const uint8_t CANTIDAD_NIVELES        = sizeof(NIVELES) / sizeof(NIVELES[0]);

OneWire oneWire(PIN_SENSOR);
DallasTemperature sensor(&oneWire);
rbdimmer_channel_t *dimmer = nullptr;

enum Estado { REPOSO, BASE, ESCALON, FINALIZADO, FALLO };
Estado estado = REPOSO;
unsigned long inicioEnsayo = 0;
unsigned long inicioEtapa = 0;
unsigned long ultimaMuestra = 0;
unsigned long ultimoPing = 0;
unsigned long ultimoDiagnostico = 0;
int indiceEtapa = -1;
uint8_t nivelAplicado = 0;
uint8_t potenciaSolicitada = 0;
bool dimmerActivo = false;
float ultimaT = NAN;
String comando = "";

const char *estadoTexto() {
  if (estado == BASE) return "BASE";
  if (estado == ESCALON) return "ESCALON";
  if (estado == REPOSO) return "REPOSO";
  if (estado == FINALIZADO) return "FIN";
  return "ERROR";
}

void apagarCalefactor() {
  if (dimmer != nullptr) {
    rbdimmer_set_level(dimmer, 0);
    rbdimmer_set_active(dimmer, false);
  }
  nivelAplicado = 0;
  potenciaSolicitada = 0;
  dimmerActivo = false;
}

void terminar(const char *motivo, bool fallo) {
  if (estado == FINALIZADO || estado == FALLO) return;
  apagarCalefactor();
  estado = fallo ? FALLO : FINALIZADO;
  Serial.printf("# FIN,%s\n", motivo);
}

bool frecuenciaOK() {
  const uint16_t hz = rbdimmer_get_frequency(FASE_AC);
  return (hz >= 55 && hz <= 65);  // Red de 60 Hz
}

float potenciaModeloDesdeNivel(float nivelPct) {
  float x = constrain(nivelPct / 100.0f, 0.0f, 1.0f);
  return 100.0f * (x - sinf(2.0f * PI * x) / (2.0f * PI));
}

uint8_t nivelParaPotencia(float pct) {
  if (pct <= 0.0f) return 0;
  if (pct >= 100.0f) return 100;
  float inferior = 0.0f, superior = 100.0f;
  for (uint8_t i = 0; i < 24; ++i) {
    float medio = 0.5f * (inferior + superior);
    if (potenciaModeloDesdeNivel(medio) < pct) inferior = medio;
    else superior = medio;
  }
  return (uint8_t)constrain((int)lroundf(0.5f*(inferior+superior)),0,100);
}

bool fijarNivel(uint8_t pct) {
  if (dimmer == nullptr || pct > 75 || !frecuenciaOK()) return false;
  uint8_t nuevoNivel = nivelParaPotencia(pct);
  if (!dimmerActivo) {
    if (rbdimmer_set_active(dimmer, true) != RBDIMMER_OK) return false;
    dimmerActivo = true;
  }
  if (rbdimmer_set_level(dimmer, nuevoNivel) != RBDIMMER_OK) return false;
  nivelAplicado = nuevoNivel;
  potenciaSolicitada = pct;
  return true;
}

void avanzarEtapa() {
  if (estado != ESCALON && estado != BASE) return;

  const int siguiente = indiceEtapa + 1;
  const int ultimo = (int)CANTIDAD_NIVELES - 1;
  if (siguiente > ultimo) {
    terminar("SECUENCIA_COMPLETA", false);
    return;
  }

  if (!fijarNivel(NIVELES[siguiente])) {
    terminar("ERROR_DIMMER_O_ZC", true);
    return;
  }
  indiceEtapa = siguiente;
  inicioEtapa = millis();
  estado = ESCALON;
  Serial.printf("# ETAPA,%d,%u\n", indiceEtapa + 1, (unsigned)potenciaSolicitada);
  Serial.printf("# DIAG,ZC=%u Hz,CONSIGNA=%u%%,NIVEL=%u,MODELO=%.2f%% (no medida)\n", (unsigned)rbdimmer_get_frequency(FASE_AC), (unsigned)potenciaSolicitada, (unsigned)nivelAplicado, potenciaModeloDesdeNivel(nivelAplicado));
}

void procesarComando(String cmd) {
  cmd.trim();
  cmd.toUpperCase();
  if (cmd.length() == 0) return;

  if (cmd == "STATUS") {
    if (estado == REPOSO) Serial.println("# LISTO,ENVIE_START");
    else Serial.printf("# ESTADO,%s\n", estadoTexto());
    return;
  }
  if (cmd == "PING") {
    ultimoPing = millis();
    return;
  }
  if (cmd == "STOP") {
    terminar("STOP_USUARIO", false);
    return;
  }
  if (cmd == "START") {
    if (estado != REPOSO) {
      Serial.println("# RECHAZADO,START,ENSAYO_YA_INICIADO");
      return;
    }
    apagarCalefactor();
    inicioEnsayo = millis();
    inicioEtapa = inicioEnsayo;
    ultimaMuestra = inicioEnsayo - MUESTREO_MS;
    ultimoPing = inicioEnsayo;
    indiceEtapa = -1;
    estado = BASE;
    Serial.println("# ACK,START");
    return;
  }
  if (cmd == "NEXT") {
    if (estado == ESCALON) {
      avanzarEtapa();
    } else {
      Serial.println("# RECHAZADO,NEXT,NO_ESTA_EN_ESCALON");
    }
    return;
  }
  Serial.println("# RECHAZADO,COMANDO_DESCONOCIDO");
}

void leerSerie() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r' || c == '\n') {
      if (comando.length()) procesarComando(comando);
      comando = "";
    } else if (comando.length() < 40) {
      comando += c;
    }
  }
}

void registrar(unsigned long ahora) {
  if (estado != BASE && estado != ESCALON) return;
  float tiempoTotal = (float)(ahora - inicioEnsayo) / 1000.0f;
  float tiempoEtapa = (float)(ahora - inicioEtapa) / 1000.0f;
  // DATA,tiempo_s,temperatura_C,potencia_solicitada_pct,etapa,estado,tiempo_etapa_s,nivel_dimmer,potencia_estimada_pct
  Serial.printf("DATA,%.2f,%.3f,%u,%d,%s,%.2f,%u,%.3f\n",
                tiempoTotal, ultimaT, (unsigned)potenciaSolicitada,
                (estado == BASE) ? 0 : indiceEtapa + 1,
                estadoTexto(), tiempoEtapa, (unsigned)nivelAplicado, potenciaModeloDesdeNivel(nivelAplicado));
}

void setup() {
  pinMode(PIN_DIMMER, OUTPUT);
  digitalWrite(PIN_DIMMER, LOW);
  Serial.begin(115200);

  sensor.begin();
  sensor.setResolution(12);
  bool correcto = sensor.getDeviceCount() > 0;

  if (rbdimmer_init() != RBDIMMER_OK) correcto = false;
  if (correcto && rbdimmer_register_zero_cross(PIN_ZERO_CROSS, FASE_AC, 0) != RBDIMMER_OK)
    correcto = false;

  if (correcto) {
    rbdimmer_config_t config = {
      .gpio_pin = PIN_DIMMER,
      .phase = FASE_AC,
      .initial_level = 0,
      .curve_type = RBDIMMER_CURVE_LINEAR
    };
    if (rbdimmer_create_channel(&config, &dimmer) != RBDIMMER_OK)
      correcto = false;
  }

  apagarCalefactor();
  if (!correcto) {
    estado = FALLO;
    Serial.println("# FIN,ERROR_INICIAL_SENSOR_O_DIMMER");
  } else {
    Serial.println("# LISTO,ENVIE_START");
    Serial.println("# CURVA,LINEAR_COMPENSADA,POTENCIA_NO_MEDIDA");
    Serial.println("# NIVELES,15,30,45,60,75");
  }
}

void loop() {
  leerSerie();
  if (estado != BASE && estado != ESCALON) {
    if (millis() - ultimoDiagnostico >= MUESTREO_MS) {
      ultimoDiagnostico = millis();
      if (estado == REPOSO) {
        sensor.requestTemperatures();
        float t = sensor.getTempCByIndex(0);
        if (!isfinite(t) || t == DEVICE_DISCONNECTED_C || t < -20.0f || t > 125.0f)
          Serial.println("# DIAG,REPOSO,ERROR_SENSOR");
        else
          Serial.printf("# DIAG,REPOSO,T=%.3f C,NIVEL=0,ZC=%u Hz\n", t,
                        (unsigned)rbdimmer_get_frequency(FASE_AC));
      } else {
        Serial.printf("# DIAG,%s,NIVEL=0\n", estadoTexto());
      }
    }
    delay(10);
    return;
  }

  unsigned long ahora = millis();
  if (ahora - ultimoPing > HEARTBEAT_MS) {
    terminar("SIN_COMUNICACION", true);
    return;
  }
  if (ahora - inicioEnsayo >= MAX_ENSAYO_MS) {
    terminar("MAX_TIEMPO_TOTAL", true);
    return;
  }
  if (estado == ESCALON && ahora - inicioEtapa >= MAX_ETAPA_MS) {
    terminar("MAX_TIEMPO_ETAPA", true);
    return;
  }
  if (estado == ESCALON && !frecuenciaOK()) {
    terminar("PERDIDA_CRUCE_CERO", true);
    return;
  }

  if (ahora - ultimaMuestra < MUESTREO_MS) {
    delay(5);
    return;
  }
  ultimaMuestra = ahora;

  sensor.requestTemperatures();
  float t = sensor.getTempCByIndex(0);
  ahora = millis();

  if (!isfinite(t) || t == DEVICE_DISCONNECTED_C || t < -20.0f || t > 125.0f) {
    terminar("ERROR_SENSOR", true);
    return;
  }
  ultimaT = t;
  if (t >= CORTE_AIRE_C) {
    terminar("CORTE_TEMPERATURA_AIRE", true);
    return;
  }

  registrar(ahora);
  if (estado == BASE && ahora - inicioEtapa >= BASE_MS) {
    avanzarEtapa();
  }
}

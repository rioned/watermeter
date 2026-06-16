#include <Arduino.h>
#include <math.h>
#include <ESP8266WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>

const char* WIFI_SSID = "MTN UrugoNet_0840";
const char* WIFI_PASS = "D2239B52";
const char* MQTT_SERVER = "192.168.0.170";
const uint16_t MQTT_PORT = 1883;
const char* MQTT_TOPIC = "watermeter/data";
const char* MQTT_CLIENT_ID = "watermeter-esp8266";

WiFiClient espClient;
PubSubClient mqtt(espClient);

#define FLOW_SENSOR_PIN  D2
const float PULSES_PER_LITER = 450.0;
#define TEMP_PIN A0
const float SERIES_RESISTOR = 10000.0;
const float NOMINAL_RESISTANCE = 10000.0;
const float NOMINAL_TEMP_C = 25.0;
const float BETA = 3950.0;
const float ADC_MAX = 1023.0;
const unsigned long SAMPLE_MS = 1000;

volatile uint32_t pulseCount = 0;
float flowRate = 0, totalLitres = 0, tempC = 0;
uint16_t rawAdc = 0;
float ntcResistance = 0;
float calibratedR25 = 0;
bool calibrated = false;
unsigned long lastSample = 0;

void IRAM_ATTR onPulse() { pulseCount++; }

void readTemperatureC(float &tempOut, uint16_t &rawOut, float &rNtcOut) {
  uint32_t acc = 0; const int N = 16;
  for (int i = 0; i < N; i++) { acc += analogRead(TEMP_PIN); delay(2); }
  float raw = acc / (float)N;
  rawOut = round(raw);
  if (raw <= 1) { rNtcOut = 0.0; tempOut = -127.0; return; }
  if (raw >= ADC_MAX) { rNtcOut = 0.0; tempOut = 127.0; return; }
  rNtcOut = SERIES_RESISTOR * raw / (ADC_MAX - raw);
  if (!calibrated) {
    calibratedR25 = rNtcOut;
    calibrated = true;
    tempOut = NOMINAL_TEMP_C;
    return;
  }
  float invT = 1.0 / (NOMINAL_TEMP_C + 273.15) + (1.0 / BETA) * log(rNtcOut / calibratedR25);
  tempOut = (1.0 / invT) - 273.15;
}

void connectWiFi() {
  Serial.print("WiFi connecting to "); Serial.println(WIFI_SSID);
  WiFi.mode(WIFI_STA); WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print('.'); }
  Serial.print("\nWiFi OK, IP "); Serial.println(WiFi.localIP());
}

void connectMQTT() {
  while (!mqtt.connected()) {
    Serial.print("MQTT connecting to "); Serial.print(MQTT_SERVER);
    if (mqtt.connect(MQTT_CLIENT_ID)) { Serial.println(" ... connected"); }
    else { Serial.print(" failed rc="); Serial.print(mqtt.state()); Serial.println(" retry in 2s"); delay(2000); }
  }
}

void setup() {
  Serial.begin(115200); delay(200);
  pinMode(FLOW_SENSOR_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(FLOW_SENSOR_PIN), onPulse, FALLING);
  connectWiFi();
  mqtt.setServer(MQTT_SERVER, MQTT_PORT);
  lastSample = millis();
  Serial.println("Flow+temp meter (MQTT/JSON) ready.");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (!mqtt.connected()) connectMQTT();
  mqtt.loop();
  unsigned long now = millis();
  if (now - lastSample >= SAMPLE_MS) {
    noInterrupts(); uint32_t count = pulseCount; pulseCount = 0; interrupts();
    float elapsedSec = (now - lastSample) / 1000.0; lastSample = now;
    float litres = count / PULSES_PER_LITER;
    flowRate = litres * (60.0 / elapsedSec); totalLitres += litres;
    readTemperatureC(tempC, rawAdc, ntcResistance);
    StaticJsonDocument<192> doc;
    doc["pulses"] = count;
    doc["flow"] = roundf(flowRate * 100) / 100.0;
    doc["total"] = roundf(totalLitres * 1000) / 1000.0;
    doc["temp"] = roundf(tempC * 10) / 10.0;
    doc["ntc_ohm"] = roundf(ntcResistance * 10) / 10.0;
    doc["adc_raw"] = rawAdc;
    char payload[192];
    size_t n = serializeJson(doc, payload, sizeof(payload));
    mqtt.publish(MQTT_TOPIC, (const uint8_t*)payload, n, false);
    Serial.println(payload);
  }
}

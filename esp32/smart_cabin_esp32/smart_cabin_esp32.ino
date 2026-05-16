#include <WiFi.h>
#include <HTTPClient.h>
#include "DHT.h"
#include "mbedtls/aes.h"
#include "mbedtls/base64.h"

// ---------------- PIN CONFIG ----------------
#define DHTPIN 4
#define DHTTYPE DHT11
#define PIR_PIN 23
#define MQ135_PIN 34
#define BUZZER_PIN 19
#define MQ2_PIN 35

const char* ENCRYPTION_KEY = "<YOUR_ENCRYPTION_KEY>";

// ---------------- WIFI CONFIG ----------------
const char* WIFI_SSID = "<YOUR_WIFI_NAME>";
const char* WIFI_PASSWORD = "<YOUR_WIFI_PASSWORD>";

// Example: http://192.168.1.25:5000/api/sensor-data
const char* SERVER_URL = "<YOUR_LAPTOP_IP>/api/sensor-data";

// Must match Flask backend API key
const char* API_KEY = "<YOUR_API_KEY>";

DHT dht(DHTPIN, DHTTYPE);

unsigned long lastSendTime = 0;
const unsigned long sendInterval = 2000;


String base64Encode(uint8_t* data, size_t length) {
  size_t outputLength = 0;
  size_t bufferSize = 4 * ((length + 2) / 3) + 1;
  unsigned char* output = new unsigned char[bufferSize];

  mbedtls_base64_encode(output, bufferSize, &outputLength, data, length);
  output[outputLength] = '\0';

  String encoded = String((char*)output);
  delete[] output;

  return encoded;
}

String encryptPayload(String plainText) {
  int blockSize = 16;
  int plainLength = plainText.length();

  int padding = blockSize - (plainLength % blockSize);
  int paddedLength = plainLength + padding;

  uint8_t* input = new uint8_t[paddedLength];
  uint8_t* output = new uint8_t[paddedLength];

  memcpy(input, plainText.c_str(), plainLength);

  for (int i = plainLength; i < paddedLength; i++) {
    input[i] = padding;
  }

  uint8_t iv[16];

  for (int i = 0; i < 16; i++) {
    iv[i] = esp_random() & 0xFF;
  }

  uint8_t ivCopy[16];
  memcpy(ivCopy, iv, 16);

  mbedtls_aes_context aes;
  mbedtls_aes_init(&aes);

  mbedtls_aes_setkey_enc(
    &aes,
    (const unsigned char*)ENCRYPTION_KEY,
    256
  );

  mbedtls_aes_crypt_cbc(
    &aes,
    MBEDTLS_AES_ENCRYPT,
    paddedLength,
    ivCopy,
    input,
    output
  );

  mbedtls_aes_free(&aes);

  String encryptedPayload = "{";
  encryptedPayload += "\"iv\":\"" + base64Encode(iv, 16) + "\",";
  encryptedPayload += "\"payload\":\"" + base64Encode(output, paddedLength) + "\"";
  encryptedPayload += "}";

  delete[] input;
  delete[] output;

  return encryptedPayload;
}


void setup() {
  Serial.begin(115200);
  delay(2000);

  Serial.println();
  Serial.println("================================");
  Serial.println("Smart Car Cabin Monitor Started");
  Serial.println("================================");

  dht.begin();
  pinMode(PIR_PIN, INPUT);

  pinMode(BUZZER_PIN, OUTPUT);
  digitalWrite(BUZZER_PIN, LOW);

  connectToWiFi();
}

void loop() {
  Serial.println("Loop running...");

  if (millis() - lastSendTime >= sendInterval) {
    lastSendTime = millis();

    // Read DHT11
    float temperature = dht.readTemperature();
    float humidity = dht.readHumidity();

    // Read PIR and MQ135
    int motion = digitalRead(PIR_PIN);
    int mq135 = analogRead(MQ135_PIN);
    int mq2 = analogRead(MQ2_PIN);

    if (isnan(temperature) || isnan(humidity)) {
      Serial.println("ERROR: Failed to read DHT11.");
      delay(2000);
      return;
    }

    // Serial.println("Sensor Readings:");
    // Serial.print("Temperature: ");
    // Serial.println(temperature);

    // Serial.print("Humidity: ");
    // Serial.println(humidity);

    // Serial.print("Motion: ");
    // Serial.println(motion);

    // Serial.print("MQ135: ");
    // Serial.println(mq135);

    // Serial.print("MQ2: ");
    // Serial.println(mq2);

    sendDataToBackend(temperature, humidity, motion, mq135, mq2);
  }

  delay(1000);
}

void connectToWiFi() {
  Serial.println("Connecting to WiFi...");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;

  while (WiFi.status() != WL_CONNECTED && attempts < 20) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("WiFi connected successfully!");
    Serial.print("ESP32 IP Address: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("WiFi connection failed.");
    Serial.println("Check WiFi name/password or hotspot.");
  }
}

void sendDataToBackend(float temperature, float humidity, int motion, int mq135, int mq2) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi not connected. Skipping backend send.");
    return;
  }

  HTTPClient http;

  Serial.println("Sending data to backend...");
  Serial.println(SERVER_URL);

  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-KEY", API_KEY);

  // mq_gas is set to 0 for now because you are not testing second gas sensor yet.
  String payload = "{";
  payload += "\"temperature\":" + String(temperature, 2) + ",";
  payload += "\"humidity\":" + String(humidity, 2) + ",";
  payload += "\"motion\":" + String(motion) + ",";
  payload += "\"mq135\":" + String(mq135) + ",";
  payload += "\"mq_gas\":" + String(mq2);
  payload += "}";

  Serial.println("Payload:");
  Serial.println(payload);

  // int responseCode = http.POST(payload);
  String encryptedPayload = encryptPayload(payload);
  Serial.println("Encrypted Payload:");
  Serial.println(encryptedPayload);

  int responseCode = http.POST(encryptedPayload);

  if (responseCode > 0) {
  String response = http.getString();

  Serial.println("Backend Response:");
  Serial.println(response);

  // 🔊 Buzzer Logic
  // Buzzer should follow ONLY the final safety_status returned by backend.
  // Do not trigger based on temperature_status because parking mode may have
  // high temperature but no motion, which should still be Safe.
  // String response = http.getString();
  // Serial.println("Backend Response:");
  // Serial.println(response);

  // Remove spaces from response so matching becomes easier
  response.replace(" ", "");

  // Danger → continuous fast beeps
  if (response.indexOf("\"safety_status\":\"Danger\"") >= 0) {
    for (int i = 0; i < 5; i++) {
      digitalWrite(BUZZER_PIN, HIGH);
      delay(150);
      digitalWrite(BUZZER_PIN, LOW);
      delay(150);
    }
  }

  // Warning → slow beep
  else if (response.indexOf("\"safety_status\":\"Warning\"") >= 0) {
    digitalWrite(BUZZER_PIN, HIGH);
    delay(400);
    digitalWrite(BUZZER_PIN, LOW);
  }
  else {
    Serial.println("BUZZER: Safe");
    digitalWrite(BUZZER_PIN, LOW);
  }
}

  Serial.print("HTTP Response Code: ");
  Serial.println(responseCode);

  if (responseCode > 0) {
    String response = http.getString();
    Serial.println("Backend Response:");
    Serial.println(response);
  } else {
    Serial.println("ERROR: Could not reach backend.");
    Serial.println("Check laptop IP, Flask server, same WiFi, or firewall.");
  }

  http.end();
}
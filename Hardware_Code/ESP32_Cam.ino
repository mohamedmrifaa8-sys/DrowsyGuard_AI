#include <Arduino.h>
#include "esp_camera.h"
#include <WiFi.h>
#include <WiFiUdp.h>

// اختار موديل الكاميرا جوه board_config.h
#include "board_config.h"

const char *ssid = "MOHAMED";
const char *password = "ASD12345";

const int UDP_PORT = 4210;
WiFiUDP udp;

// GPIO13 (TX) -> Nano D0 (RX)
#define NANO_TX_PIN 13
#define NANO_BAUD 9600

void startCameraServer();
void setupLedFlash();

void setup() {
  Serial.begin(115200);                                  // debug بس (USB)
  Serial2.begin(NANO_BAUD, SERIAL_8N1, -1, NANO_TX_PIN); // للنانو
  Serial.println();

  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.frame_size = FRAMESIZE_UXGA;
  config.pixel_format = PIXFORMAT_JPEG;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.jpeg_quality = 12;
  config.fb_count = 1;

  if (psramFound()) {
    config.jpeg_quality = 10;
    config.fb_count = 2;
    config.grab_mode = CAMERA_GRAB_LATEST;
  } else {
    config.frame_size = FRAMESIZE_SVGA;
    config.fb_location = CAMERA_FB_IN_DRAM;
  }

  if (esp_camera_init(&config) != ESP_OK) {
    Serial.println("CAMERA FAIL");
    return;
  }

  sensor_t *s = esp_camera_sensor_get();
  if (s != NULL) {
    s->set_framesize(s, FRAMESIZE_QVGA);
  }

  WiFi.mode(WIFI_STA);
  WiFi.begin(ssid, password);
  WiFi.setSleep(false);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());   // حط الـ IP ده في بايثون

  startCameraServer();
  udp.begin(UDP_PORT);

  Serial.println("UDP ready on port 4210");
}

void loop() {
  int len = udp.parsePacket();
  if (len > 0) {
    char c = 0;
    while (udp.available()) {
      char x = udp.read();
      if (x == '0' || x == '1' || x == '2' || x == '3' || x == 'N') c = x;
    }
    if (c != 0) {
      Serial2.write(c);          // بيروح للنانو
      Serial.print("Got: ");     // debug
      Serial.println(c);
    }
  }
  delay(5);
}
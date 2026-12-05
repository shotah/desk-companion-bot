#pragma once

#include <Arduino.h>

// Display — RM67162 QSPI (LilyGO T-Display-S3 AMOLED Touch V2.0)
constexpr uint8_t PIN_LCD_CS = 6;
constexpr uint8_t PIN_LCD_SCK = 47;
constexpr uint8_t PIN_LCD_D0 = 18;
constexpr uint8_t PIN_LCD_D1 = 7;
constexpr uint8_t PIN_LCD_D2 = 48;
constexpr uint8_t PIN_LCD_D3 = 5;
constexpr uint8_t PIN_LCD_RST = 17;
constexpr uint8_t PIN_LCD_PWR_EN = 38;

constexpr uint16_t SCREEN_W = 536;
constexpr uint16_t SCREEN_H = 240;
constexpr uint8_t DISPLAY_ROTATION = 1;

// Touch — CST816S I2C
constexpr uint8_t PIN_TOUCH_SDA = 3;
constexpr uint8_t PIN_TOUCH_SCL = 2;
constexpr uint8_t PIN_TOUCH_IRQ = 21;
constexpr int8_t PIN_TOUCH_RST = -1;
constexpr uint8_t TOUCH_I2C_ADDR = 0x15;

// Set to 0 via build_flags (-DTIM_SERVOS_ENABLED=0) for display-only bench tests.
#ifndef TIM_SERVOS_ENABLED
#define TIM_SERVOS_ENABLED 1
#endif

enum JointId : uint8_t {
  JOINT_BASE_YAW = 0,
  JOINT_LOWER_LAT = 1,
  JOINT_NECK_PITCH = 2,
  JOINT_UPPER_LAT = 3,
  JOINT_HEAD_YAW = 4,
  JOINT_COUNT = 5,
};

struct JointConfig {
  uint8_t pin;
  float min_deg;
  float max_deg;
  uint16_t min_us;
  uint16_t max_us;
  uint16_t center_us;
  float trim_deg;
  bool invert;
};

// UNVERIFIED_PIN_AUDIT: GPIO 10–14 are candidates only — confirm against LilyGO
// header breakout and board revision before wiring (see docs/hardware.md).
constexpr JointConfig kJointConfigs[JOINT_COUNT] = {
    {10, -45.0f, 45.0f, 500, 2400, 1500, 0.0f, false},  // Servo 1 — base yaw
    {11, -30.0f, 30.0f, 500, 2400, 1500, 0.0f, false},  // Servo 2 — lower lateral
    {12, -30.0f, 30.0f, 500, 2400, 1500, 0.0f, false},  // Servo 3 — neck pitch
    {13, -30.0f, 30.0f, 500, 2400, 1500, 0.0f, false},  // Servo 4 — upper lateral
    {14, -55.0f, 55.0f, 500, 2400, 1500, 0.0f, false},  // Servo 5 — head yaw
};

constexpr uint16_t SERVO_TICK_MS = 20;
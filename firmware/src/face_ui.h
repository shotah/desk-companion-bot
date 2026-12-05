#pragma once

#include <AnimatedGIF.h>
#include <Arduino.h>
#include <TouchDrvCSTXXX.hpp>
#include <Wire.h>

#include "motions.h"
#include "tim_config.h"

class Arduino_Canvas;
class Arduino_ESP32QSPI;
class Arduino_RM67162;

enum UiMode : uint8_t {
  UI_MENU,
  UI_PLAYING,
};

enum Persona : uint8_t {
  PERSONA_MALE = 0,
  PERSONA_FEMALE = 1,
};

enum FaceTheme : uint8_t {
  THEME_DARK = 0,
  THEME_LIGHT = 1,
};

struct TouchEvent {
  bool tapped = false;
  int8_t preset_index = -1;
  bool exit_playing = false;
};

class FaceUI {
 public:
  bool begin();
  void showMenu();
  void showMotion(uint8_t preset_index);
  TouchEvent update(uint32_t now_ms, const Pose &current_pose, bool motion_playing);
  UiMode mode() const;
  bool isUsingGif() const;

  void setPersona(Persona persona);
  void setTheme(FaceTheme theme);
  Persona persona() const;
  FaceTheme theme() const;

 private:
  void closeGif();
  bool openGif(const char *path);
  void drawGifLine(GIFDRAW *pDraw);
  void renderProceduralEyes(uint32_t now_ms, const Pose &pose);
  void drawPlayingFooter(const MotionPreset &preset);
  void drawTopBar();
  void fillThemeScreen();
  bool resolveGifPath(const MotionPreset &preset, char *path, size_t path_len) const;
  int8_t hitTestMenu(int16_t x, int16_t y) const;
  bool hitTestPersonaPill(int16_t x, int16_t y) const;
  bool hitTestThemePill(int16_t x, int16_t y) const;
  bool hitTestPagePill(int16_t x, int16_t y) const;
  uint8_t totalMenuPages() const;
  void mapTouchToLandscape(int16_t raw_x, int16_t raw_y, int16_t &out_x,
                           int16_t &out_y) const;
  uint16_t themeBackground() const;
  uint16_t themeTileFill() const;
  uint16_t themeInk() const;
  uint16_t themeMuted() const;
  uint16_t themeFooter() const;

  static void gifDrawThunk(GIFDRAW *pDraw);
  static void *gifOpenThunk(const char *path, int32_t *size);
  static void gifCloseThunk(void *handle);
  static int32_t gifReadThunk(GIFFILE *file, uint8_t *buffer, int32_t length);
  static int32_t gifSeekThunk(GIFFILE *file, int32_t position);

  UiMode mode_ = UI_MENU;
  bool using_gif_ = false;
  int8_t active_preset_ = -1;
  Persona persona_ = PERSONA_MALE;
  FaceTheme theme_ = THEME_DARK;
  uint8_t menu_page_ = 0;

  uint32_t last_anim_ms_ = 0;
  uint32_t next_gif_frame_ms_ = 0;
  uint32_t last_tap_ms_ = 0;
  bool touch_down_ = false;

  int16_t gif_off_x_ = 0;
  int16_t gif_off_y_ = 0;

  static constexpr uint8_t kTilesPerPage = 6;
  static constexpr uint8_t kMenuCols = 3;
  static constexpr uint8_t kMenuRows = 2;
  static constexpr int16_t kMenuSideMargin = 12;
  static constexpr int16_t kMenuGap = 8;
  static constexpr int16_t kGridTopY = 48;
  static constexpr int16_t kGridBottomMargin = 8;
  static constexpr int16_t kPillY = 6;
  static constexpr int16_t kPillH = 34;
  static constexpr int16_t kPillLeftX = 12;
  static constexpr int16_t kPillLeftW = 200;
  static constexpr int16_t kPillMidX = 222;
  static constexpr int16_t kPillMidW = 176;
  static constexpr int16_t kPillPageX = 408;
  static constexpr int16_t kPillPageW = 116;

  int16_t tile_x_[kTilesPerPage]{};
  int16_t tile_y_[kTilesPerPage]{};
  int8_t tile_preset_[kTilesPerPage]{};
  int16_t tile_w_ = 0;
  int16_t tile_h_ = 0;

  uint16_t line_buf_[SCREEN_W]{};

  TouchDrvCSTXXX touch_;
  AnimatedGIF gif_;
  Arduino_ESP32QSPI *bus_ = nullptr;
  Arduino_RM67162 *panel_ = nullptr;
  Arduino_Canvas *canvas_ = nullptr;

  static FaceUI *s_instance_;
};
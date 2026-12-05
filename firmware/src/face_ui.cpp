#include "face_ui.h"

#include <Arduino_GFX_Library.h>
#include <FS.h>
#include <LittleFS.h>
#include <math.h>
#include <string.h>

namespace {

constexpr uint16_t kColorBlack = 0x0000;
constexpr uint16_t kColorCharcoalTile = 0x3186;
constexpr uint16_t kColorParchment = 0xF79C;
constexpr uint16_t kColorInk = 0x10A3;
constexpr uint16_t kColorCreamTile = 0xFFDF;
constexpr uint16_t kColorLabelDark = 0xE71C;
constexpr uint16_t kColorDimDark = 0x7BEF;
constexpr uint16_t kColorFooterLight = 0x52AA;
constexpr uint16_t kColorWhite = 0xFFFF;
constexpr uint16_t kColorIris = 0x4A6F;
constexpr uint16_t kColorHighlight = 0xDEFB;
constexpr uint16_t kAccentMale = 0x277A;
constexpr uint16_t kAccentFemale = 0xFCA7;

constexpr int16_t kTouchPortraitW = 240;
constexpr int16_t kTouchPortraitH = 536;

constexpr uint32_t kTapLockoutMs = 250;
constexpr uint32_t kFallbackFrameMs = 33;

}  // namespace

FaceUI *FaceUI::s_instance_ = nullptr;

UiMode FaceUI::mode() const { return mode_; }

bool FaceUI::isUsingGif() const { return using_gif_; }

Persona FaceUI::persona() const { return persona_; }

FaceTheme FaceUI::theme() const { return theme_; }

void FaceUI::setPersona(Persona persona) {
  if (persona_ == persona) {
    return;
  }
  persona_ = persona;
  if (mode_ == UI_MENU) {
    showMenu();
  } else if (mode_ == UI_PLAYING && active_preset_ >= 0) {
    showMotion(static_cast<uint8_t>(active_preset_));
  }
}

void FaceUI::setTheme(FaceTheme theme) {
  if (theme_ == theme) {
    return;
  }
  theme_ = theme;
  if (mode_ == UI_MENU) {
    showMenu();
  } else if (mode_ == UI_PLAYING && active_preset_ >= 0) {
    showMotion(static_cast<uint8_t>(active_preset_));
  }
}

uint16_t FaceUI::themeBackground() const {
  return theme_ == THEME_DARK ? kColorBlack : kColorParchment;
}

uint16_t FaceUI::themeTileFill() const {
  return theme_ == THEME_DARK ? kColorCharcoalTile : kColorCreamTile;
}

uint16_t FaceUI::themeInk() const {
  return theme_ == THEME_DARK ? kColorLabelDark : kColorInk;
}

uint16_t FaceUI::themeMuted() const {
  return theme_ == THEME_DARK ? kColorDimDark : kColorFooterLight;
}

uint16_t FaceUI::themeFooter() const {
  return theme_ == THEME_DARK ? kColorDimDark : kColorFooterLight;
}

void FaceUI::fillThemeScreen() { canvas_->fillScreen(themeBackground()); }

bool FaceUI::resolveGifPath(const MotionPreset &preset, char *path,
                            size_t path_len) const {
  snprintf(path, path_len, "/gifs/%s_%s/%s.gif",
           persona_ == PERSONA_MALE ? "male" : "female",
           theme_ == THEME_DARK ? "dark" : "light", preset.id);
  return LittleFS.exists(path);
}

bool FaceUI::hitTestPersonaPill(int16_t x, int16_t y) const {
  return x >= kPillLeftX && x < kPillLeftX + kPillLeftW && y >= kPillY &&
         y < kPillY + kPillH;
}

bool FaceUI::hitTestThemePill(int16_t x, int16_t y) const {
  return x >= kPillMidX && x < kPillMidX + kPillMidW && y >= kPillY &&
         y < kPillY + kPillH;
}

bool FaceUI::hitTestPagePill(int16_t x, int16_t y) const {
  return x >= kPillPageX && x < kPillPageX + kPillPageW && y >= kPillY &&
         y < kPillY + kPillH;
}

uint8_t FaceUI::totalMenuPages() const {
  return static_cast<uint8_t>((PRESET_COUNT + kTilesPerPage - 1) / kTilesPerPage);
}

void FaceUI::drawTopBar() {
  const uint16_t pill_fill = themeTileFill();
  const uint16_t pill_text = themeInk();
  const uint16_t persona_accent =
      persona_ == PERSONA_MALE ? kAccentMale : kAccentFemale;

  canvas_->fillRoundRect(kPillLeftX, kPillY, kPillLeftW, kPillH, 12, pill_fill);
  canvas_->fillRoundRect(kPillLeftX + 4, kPillY + 4, 6, kPillH - 8, 3,
                         persona_accent);
  canvas_->setTextColor(pill_text);
  canvas_->setTextSize(2);
  canvas_->setCursor(kPillLeftX + 18, kPillY + 10);
  if (persona_ == PERSONA_MALE) {
    canvas_->print(F("MALE"));
  } else {
    canvas_->print(F("FEMALE"));
  }

  if (theme_ == THEME_DARK) {
    canvas_->fillRoundRect(kPillMidX, kPillY, kPillMidW, kPillH, 12, pill_fill);
    canvas_->drawRoundRect(kPillMidX, kPillY, kPillMidW, kPillH, 12,
                           kColorDimDark);
    canvas_->setTextColor(pill_text);
  } else {
    canvas_->fillRoundRect(kPillMidX, kPillY, kPillMidW, kPillH, 12,
                           kColorParchment);
    canvas_->drawRoundRect(kPillMidX, kPillY, kPillMidW, kPillH, 12, kColorInk);
    canvas_->setTextColor(kColorInk);
  }
  canvas_->setTextSize(2);
  canvas_->setCursor(kPillMidX + 18, kPillY + 10);
  if (theme_ == THEME_DARK) {
    canvas_->print(F("DARK"));
  } else {
    canvas_->print(F("LIGHT"));
  }

  canvas_->fillRoundRect(kPillPageX, kPillY, kPillPageW, kPillH, 12, pill_fill);
  canvas_->drawRoundRect(kPillPageX, kPillY, kPillPageW, kPillH, 12,
                         theme_ == THEME_DARK ? kColorDimDark : kColorInk);
  canvas_->setTextColor(pill_text);
  canvas_->setTextSize(2);
  canvas_->setCursor(kPillPageX + 8, kPillY + 10);
  canvas_->print(F("< "));
  canvas_->print(menu_page_ + 1);
  canvas_->print(F("/"));
  canvas_->print(totalMenuPages());
  canvas_->print(F(" >"));
}

void FaceUI::mapTouchToLandscape(int16_t raw_x, int16_t raw_y, int16_t &out_x,
                                 int16_t &out_y) const {
#if DISPLAY_ROTATION == 1
  out_x = raw_y;
  out_y = static_cast<int16_t>((kTouchPortraitW - 1) - raw_x);
#elif DISPLAY_ROTATION == 3
  out_x = static_cast<int16_t>((kTouchPortraitH - 1) - raw_y);
  out_y = raw_x;
#else
  out_x = raw_x;
  out_y = raw_y;
#endif
  if (out_x < 0) {
    out_x = 0;
  }
  if (out_y < 0) {
    out_y = 0;
  }
  if (out_x >= static_cast<int16_t>(SCREEN_W)) {
    out_x = static_cast<int16_t>(SCREEN_W - 1);
  }
  if (out_y >= static_cast<int16_t>(SCREEN_H)) {
    out_y = static_cast<int16_t>(SCREEN_H - 1);
  }
}

bool FaceUI::begin() {
  s_instance_ = this;

  pinMode(PIN_LCD_PWR_EN, OUTPUT);
  digitalWrite(PIN_LCD_PWR_EN, HIGH);
  delay(100);

  bus_ = new Arduino_ESP32QSPI(PIN_LCD_CS, PIN_LCD_SCK, PIN_LCD_D0, PIN_LCD_D1,
                                PIN_LCD_D2, PIN_LCD_D3);
  panel_ = new Arduino_RM67162(bus_, PIN_LCD_RST, DISPLAY_ROTATION);
  if (!panel_->begin()) {
    Serial.println(F("FaceUI: panel begin failed"));
    return false;
  }
  panel_->setBrightness(220);

  canvas_ = new Arduino_Canvas(SCREEN_W, SCREEN_H, panel_, 0, 0, 0);
  if (!canvas_->begin(GFX_SKIP_OUTPUT_BEGIN)) {
    Serial.println(F("FaceUI: canvas begin failed"));
    return false;
  }

  Wire.begin(PIN_TOUCH_SDA, PIN_TOUCH_SCL);
  touch_.setPins(PIN_TOUCH_RST, PIN_TOUCH_IRQ);
  if (!touch_.begin(Wire, TOUCH_I2C_ADDR, PIN_TOUCH_SDA, PIN_TOUCH_SCL)) {
    Serial.println(F("FaceUI: touch init failed (continuing without touch)"));
  }

  gif_.begin(LITTLE_ENDIAN_PIXELS);
  showMenu();
  return true;
}

void FaceUI::closeGif() {
  if (using_gif_) {
    gif_.close();
    using_gif_ = false;
  }
}

void FaceUI::showMenu() {
  closeGif();
  mode_ = UI_MENU;
  active_preset_ = -1;

  const int16_t inner_w = static_cast<int16_t>(
      SCREEN_W - 2 * kMenuSideMargin - (kMenuCols - 1) * kMenuGap);
  const int16_t inner_h = static_cast<int16_t>(
      SCREEN_H - kGridTopY - kGridBottomMargin - (kMenuRows - 1) * kMenuGap);
  tile_w_ = inner_w / kMenuCols;
  tile_h_ = inner_h / kMenuRows;

  fillThemeScreen();
  drawTopBar();

  const uint8_t page_start = static_cast<uint8_t>(menu_page_ * kTilesPerPage);
  const uint8_t page_end =
      page_start + kTilesPerPage < PRESET_COUNT
          ? static_cast<uint8_t>(page_start + kTilesPerPage)
          : PRESET_COUNT;

  for (uint8_t slot = 0; slot < kTilesPerPage; ++slot) {
    const uint8_t col = slot % kMenuCols;
    const uint8_t row = slot / kMenuCols;
    tile_x_[slot] = static_cast<int16_t>(kMenuSideMargin +
                                         col * (tile_w_ + kMenuGap));
    tile_y_[slot] =
        static_cast<int16_t>(kGridTopY + row * (tile_h_ + kMenuGap));

    const uint8_t preset_idx = static_cast<uint8_t>(page_start + slot);
    if (preset_idx >= page_end) {
      tile_preset_[slot] = -1;
      continue;
    }
    tile_preset_[slot] = static_cast<int8_t>(preset_idx);

    const MotionPreset &preset = kMotionPresets[preset_idx];
    const int16_t x = tile_x_[slot];
    const int16_t y = tile_y_[slot];

    canvas_->fillRoundRect(x, y, tile_w_, tile_h_, 10, themeTileFill());
    canvas_->fillRoundRect(x + 12, y + 8, tile_w_ - 24, 5, 2,
                           preset.accent_rgb565);

    canvas_->setTextColor(themeMuted());
    canvas_->setTextSize(1);
    canvas_->setCursor(x + 10, y + 18);
    canvas_->print(preset_idx + 1);

    canvas_->setTextColor(themeInk());
    canvas_->setTextSize(2);
    const int16_t label_len =
        static_cast<int16_t>(strlen(preset.label)) * 12;
    const int16_t label_x = x + (tile_w_ - label_len) / 2;
    const int16_t label_y = y + tile_h_ / 2 - 4;
    canvas_->setCursor(label_x, label_y);
    canvas_->print(preset.label);
  }

  canvas_->flush();
}

int8_t FaceUI::hitTestMenu(int16_t x, int16_t y) const {
  for (uint8_t slot = 0; slot < kTilesPerPage; ++slot) {
    if (x >= tile_x_[slot] && x < tile_x_[slot] + tile_w_ &&
        y >= tile_y_[slot] && y < tile_y_[slot] + tile_h_) {
      return tile_preset_[slot];
    }
  }
  return -1;
}

void *FaceUI::gifOpenThunk(const char *path, int32_t *size) {
  static File file;
  file = LittleFS.open(path, FILE_READ);
  if (!file) {
    return nullptr;
  }
  *size = static_cast<int32_t>(file.size());
  return &file;
}

void FaceUI::gifCloseThunk(void *handle) {
  File *file = static_cast<File *>(handle);
  if (file) {
    file->close();
  }
}

int32_t FaceUI::gifReadThunk(GIFFILE *file, uint8_t *buffer, int32_t length) {
  if (file->iPos >= file->iSize) {
    return 0;
  }
  int32_t bytes = length;
  File *f = static_cast<File *>(file->fHandle);
  if ((file->iSize - file->iPos) < length) {
    bytes = file->iSize - file->iPos;
  }
  if (bytes <= 0) {
    return 0;
  }
  bytes = static_cast<int32_t>(f->read(buffer, bytes));
  file->iPos = f->position();
  return bytes;
}

int32_t FaceUI::gifSeekThunk(GIFFILE *file, int32_t position) {
  File *f = static_cast<File *>(file->fHandle);
  f->seek(position);
  file->iPos = static_cast<int32_t>(f->position());
  return file->iPos;
}

void FaceUI::gifDrawThunk(GIFDRAW *pDraw) {
  if (s_instance_ != nullptr) {
    s_instance_->drawGifLine(pDraw);
  }
}

void FaceUI::drawGifLine(GIFDRAW *pDraw) {
  int iWidth = pDraw->iWidth;
  const int16_t dst_x =
      static_cast<int16_t>(gif_off_x_ + pDraw->iX);
  const int16_t dst_y =
      static_cast<int16_t>(gif_off_y_ + pDraw->iY + pDraw->y);

  if (dst_y < 0 || dst_y >= static_cast<int16_t>(SCREEN_H) || dst_x >= SCREEN_W) {
    return;
  }
  if (dst_x + iWidth > SCREEN_W) {
    iWidth = SCREEN_W - dst_x;
  }
  if (iWidth <= 0) {
    return;
  }

  uint8_t *pixels = pDraw->pPixels;
  if (pDraw->ucDisposalMethod == 2) {
    for (int x = 0; x < iWidth; ++x) {
      if (pixels[x] == pDraw->ucTransparent) {
        pixels[x] = pDraw->ucBackground;
      }
    }
    pDraw->ucHasTransparency = 0;
  }

  uint16_t *palette = pDraw->pPalette;

  if (pDraw->ucHasTransparency) {
    uint8_t *end = pixels + iWidth;
    int x = 0;
    while (x < iWidth) {
      int run = 0;
      while (pixels < end && *pixels != pDraw->ucTransparent) {
        line_buf_[run++] = palette[*pixels++];
      }
      if (run > 0) {
        canvas_->draw16bitRGBBitmap(static_cast<int16_t>(dst_x + x), dst_y,
                                    line_buf_, run, 1);
        x += run;
      }
      while (pixels < end && *pixels == pDraw->ucTransparent) {
        ++pixels;
        ++x;
      }
    }
  } else {
    for (int x = 0; x < iWidth; ++x) {
      line_buf_[x] = palette[pixels[x]];
    }
    canvas_->draw16bitRGBBitmap(dst_x, dst_y, line_buf_, iWidth, 1);
  }
}

bool FaceUI::openGif(const char *path) {
  closeGif();
  if (gif_.open(path, gifOpenThunk, gifCloseThunk, gifReadThunk, gifSeekThunk,
                gifDrawThunk) == 0) {
    return false;
  }

  const int gw = gif_.getCanvasWidth();
  const int gh = gif_.getCanvasHeight();
  gif_off_x_ = (SCREEN_W - gw) / 2;
  gif_off_y_ = (SCREEN_H - gh) / 2;
  if (gif_off_y_ > static_cast<int16_t>(SCREEN_H - 24)) {
    gif_off_y_ = static_cast<int16_t>((SCREEN_H - 24 - gh) / 2);
  }
  using_gif_ = true;
  return true;
}

void FaceUI::showMotion(uint8_t preset_index) {
  if (preset_index >= PRESET_COUNT) {
    return;
  }

  mode_ = UI_PLAYING;
  active_preset_ = static_cast<int8_t>(preset_index);
  next_gif_frame_ms_ = 0;
  last_anim_ms_ = 0;

  fillThemeScreen();

  const MotionPreset &preset = kMotionPresets[preset_index];
  char variant_path[64];
  const bool has_variant = resolveGifPath(preset, variant_path, sizeof(variant_path));
  bool opened = false;
  if (has_variant) {
    opened = openGif(variant_path);
  }
  if (!opened && LittleFS.exists(preset.gif_path)) {
    opened = openGif(preset.gif_path);
  }
  if (opened) {
    int delay_ms = 0;
    gif_.playFrame(false, &delay_ms);
    drawPlayingFooter(preset);
    canvas_->flush();
    next_gif_frame_ms_ = millis() + static_cast<uint32_t>(delay_ms < 1 ? 10 : delay_ms);
  } else {
    using_gif_ = false;
    const Pose neutral = {{0.0f, 0.0f, 0.0f, 0.0f, 0.0f}};
    renderProceduralEyes(millis(), neutral);
    canvas_->flush();
  }
}

void FaceUI::drawPlayingFooter(const MotionPreset &preset) {
  canvas_->setTextColor(themeFooter());
  canvas_->setTextSize(1);
  canvas_->setCursor(12, SCREEN_H - 14);
  canvas_->print(preset.label);
  canvas_->print(F("  *  tap for menu"));
}

static void drawEye(Arduino_Canvas *canvas, int16_t cx, int16_t cy, int16_t rx,
                    int16_t ry, int16_t gaze_x, int16_t gaze_y, float lid_open,
                    uint16_t lid_bg) {
  canvas->fillRoundRect(cx - rx, cy - ry, rx * 2, ry * 2, ry, kColorWhite);
  const int16_t iris_r = ry / 2 + 2;
  canvas->fillCircle(static_cast<int16_t>(cx + gaze_x),
                     static_cast<int16_t>(cy + gaze_y), iris_r, kColorIris);
  canvas->fillCircle(static_cast<int16_t>(cx + gaze_x - 2),
                     static_cast<int16_t>(cy + gaze_y - 2), 2, kColorHighlight);

  if (lid_open < 1.0f) {
    const int16_t cover_h =
        static_cast<int16_t>((1.0f - lid_open) * static_cast<float>(ry * 2));
    canvas->fillRoundRect(cx - rx, cy - ry, rx * 2, cover_h, ry, lid_bg);
  }
}

void FaceUI::renderProceduralEyes(uint32_t now_ms, const Pose &pose) {
  if (active_preset_ < 0 || active_preset_ >= static_cast<int8_t>(PRESET_COUNT)) {
    return;
  }
  const MotionPreset &preset = kMotionPresets[active_preset_];

  fillThemeScreen();
  const uint16_t lid_bg = themeBackground();

  const float yaw = pose.deg[JOINT_HEAD_YAW];
  const float pitch = pose.deg[JOINT_NECK_PITCH];
  const int16_t gaze_x =
      static_cast<int16_t>(constrain(yaw * 0.35f, -14.0f, 14.0f));
  const int16_t gaze_y =
      static_cast<int16_t>(constrain(pitch * 0.25f, -10.0f, 10.0f));

  float lid = 1.0f;
  const uint32_t blink_phase = now_ms % 4200U;
  if (blink_phase < 120U) {
    lid = 1.0f - static_cast<float>(blink_phase) / 120.0f;
  } else if (blink_phase < 240U) {
    lid = static_cast<float>(blink_phase - 120U) / 120.0f;
  }

  int16_t eye_rx = 38;
  int16_t eye_ry = 28;
  int16_t eye_gap = 70;
  int16_t eye_cy = 96;
  float bounce = 0.0f;

  switch (preset.fallback_expr) {
    case EXPR_LOOK:
      eye_gap = 74;
      break;
    case EXPR_CURIOUS:
      eye_ry = 32;
      eye_cy = 92;
      break;
    case EXPR_HAPPY:
      eye_ry = 22;
      eye_cy = 100;
      break;
    case EXPR_DANCE:
      bounce = sinf(static_cast<float>(now_ms) * 0.012f) * 6.0f;
      break;
    case EXPR_SLEEPY:
      lid = fminf(lid, 0.45f);
      eye_cy = 108;
      break;
    case EXPR_NEUTRAL:
    default:
      break;
  }

  eye_cy = static_cast<int16_t>(eye_cy + static_cast<int16_t>(bounce));
  const int16_t left_cx = SCREEN_W / 2 - eye_gap;
  const int16_t right_cx = SCREEN_W / 2 + eye_gap;

  drawEye(canvas_, left_cx, eye_cy, eye_rx, eye_ry, gaze_x, gaze_y, lid, lid_bg);
  drawEye(canvas_, right_cx, eye_cy, eye_rx, eye_ry, gaze_x, gaze_y, lid, lid_bg);

  const uint16_t expr_ink = themeInk();
  if (preset.fallback_expr == EXPR_HAPPY) {
    canvas_->drawRoundRect(left_cx - 26, eye_cy + 34, 52, 18, 8, expr_ink);
    canvas_->drawRoundRect(right_cx - 26, eye_cy + 34, 52, 18, 8, expr_ink);
  } else if (preset.fallback_expr == EXPR_CURIOUS) {
    canvas_->fillRoundRect(left_cx - 34, eye_cy - 46, 18, 8, 4, expr_ink);
    canvas_->fillRoundRect(right_cx + 16, eye_cy - 42, 22, 8, 4, expr_ink);
  } else if (preset.fallback_expr == EXPR_SLEEPY) {
    canvas_->setTextColor(themeMuted());
    canvas_->setTextSize(2);
    canvas_->setCursor(SCREEN_W / 2 - 24, eye_cy + 40);
    canvas_->print(F("z"));
  }

  drawPlayingFooter(preset);
}

TouchEvent FaceUI::update(uint32_t now_ms, const Pose &current_pose,
                          bool motion_playing) {
  (void)motion_playing;
  TouchEvent ev;

  TouchPoints points = touch_.getTouchPoints();
  if (points.hasPoints()) {
    if (!touch_down_) {
      if (now_ms - last_tap_ms_ >= kTapLockoutMs) {
        const TouchPoint &pt = points.getPoint(0);
        int16_t lx = 0;
        int16_t ly = 0;
        mapTouchToLandscape(static_cast<int16_t>(pt.x),
                            static_cast<int16_t>(pt.y), lx, ly);

        if (mode_ == UI_MENU) {
          if (hitTestPersonaPill(lx, ly)) {
            setPersona(persona_ == PERSONA_MALE ? PERSONA_FEMALE : PERSONA_MALE);
          } else if (hitTestThemePill(lx, ly)) {
            setTheme(theme_ == THEME_DARK ? THEME_LIGHT : THEME_DARK);
          } else if (hitTestPagePill(lx, ly)) {
            menu_page_ = static_cast<uint8_t>((menu_page_ + 1) % totalMenuPages());
            showMenu();
          } else {
            const int8_t hit = hitTestMenu(lx, ly);
            if (hit >= 0) {
              ev.tapped = true;
              ev.preset_index = hit;
            }
          }
        } else {
          ev.tapped = true;
          ev.exit_playing = true;
        }
        last_tap_ms_ = now_ms;
      }
      touch_down_ = true;
    }
  } else {
    touch_down_ = false;
  }

  if (mode_ == UI_PLAYING) {
    if (using_gif_) {
      if (now_ms >= next_gif_frame_ms_) {
        int delay_ms = 0;
        if (gif_.playFrame(false, &delay_ms) == 0) {
          fillThemeScreen();
          gif_.reset();
          gif_.playFrame(false, &delay_ms);
        }
        drawPlayingFooter(kMotionPresets[active_preset_]);
        canvas_->flush();
        next_gif_frame_ms_ =
            now_ms + static_cast<uint32_t>(delay_ms < 1 ? 10 : delay_ms);
      }
    } else if (now_ms - last_anim_ms_ >= kFallbackFrameMs) {
      last_anim_ms_ = now_ms;
      renderProceduralEyes(now_ms, current_pose);
      canvas_->flush();
    }
  }

  return ev;
}
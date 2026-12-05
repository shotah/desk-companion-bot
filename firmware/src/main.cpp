#include <Arduino.h>
#include <FS.h>
#include <LittleFS.h>
#include <cstring>
#include <strings.h>

#include "face_ui.h"
#include "motion_player.h"
#include "tim_config.h"

namespace {

MotionPlayer g_motion;
FaceUI g_face;

char g_line_buf[128];
uint8_t g_line_len = 0;

void printBanner(bool fs_ok) {
  Serial.println();
  Serial.println(F("=== TIM Phase 1 firmware ==="));
  Serial.printf("Board: %s @ %lu MHz\n", ESP.getChipModel(),
                static_cast<unsigned long>(ESP.getCpuFreqMHz()));
  Serial.printf("PSRAM: %s (%u bytes)\n",
                psramFound() ? "yes" : "no",
                static_cast<unsigned>(ESP.getPsramSize()));
  Serial.printf("LittleFS: %s\n", fs_ok ? "mounted" : "mount failed");
  Serial.printf("TIM_SERVOS_ENABLED: %d\n", TIM_SERVOS_ENABLED);
  Serial.println(F("Type 'help' for USB CLI commands."));
}

void printHelp() {
  Serial.println(F("Commands:"));
  Serial.println(F("  help"));
  Serial.println(F("  0..9 | play <id|name>  — preset + face screen"));
  Serial.println(F("  menu              — show touch menu"));
  Serial.println(F("  neutral           — smooth return to neutral"));
  Serial.println(F("  pose <b,l,p,u,h>  — move to joint angles (deg)"));
  Serial.println(F("  persona [male|female] — face persona (toggle if omitted)"));
  Serial.println(F("  theme [dark|light]    — face theme (toggle if omitted)"));
  Serial.println(F("  status            — pose / UI / motion state"));
}

void printStatus() {
  const Pose &pose = g_motion.currentPose();
  Serial.printf(
      "pose deg: base=%.1f lower=%.1f pitch=%.1f upper=%.1f head=%.1f\n",
      pose.deg[JOINT_BASE_YAW], pose.deg[JOINT_LOWER_LAT],
      pose.deg[JOINT_NECK_PITCH], pose.deg[JOINT_UPPER_LAT],
      pose.deg[JOINT_HEAD_YAW]);
  Serial.printf("motion playing: %s preset: %d\n",
                g_motion.isPlaying() ? "yes" : "no",
                static_cast<int>(g_motion.activePresetIndex()));
  Serial.printf("ui mode: %s  gif: %s\n",
                g_face.mode() == UI_MENU ? "menu" : "playing",
                g_face.isUsingGif() ? "yes" : "fallback");
  Serial.printf("persona: %s  theme: %s\n",
                g_face.persona() == PERSONA_MALE ? "male" : "female",
                g_face.theme() == THEME_DARK ? "dark" : "light");
}

void runPreset(uint8_t index) {
  if (!g_motion.play(index)) {
    Serial.printf("Preset %u rejected\n", static_cast<unsigned>(index));
    return;
  }
  g_face.showMotion(index);
}

bool parsePresetIndex(const char *text, uint8_t *out_index) {
  if (text == nullptr || text[0] == '\0') {
    return false;
  }
  if (strncmp(text, "play", 4) == 0) {
    text += 4;
    while (*text == ' ') {
      ++text;
    }
  }
  if (text[0] == '\0') {
    return false;
  }

  char *end = nullptr;
  const long id = strtol(text, &end, 10);
  if (end != text && *end == '\0' && id >= 0 && id < PRESET_COUNT) {
    *out_index = static_cast<uint8_t>(id);
    return true;
  }

  for (uint8_t i = 0; i < PRESET_COUNT; ++i) {
    if (strcasecmp(text, kMotionPresets[i].id) == 0) {
      *out_index = i;
      return true;
    }
  }
  return false;
}

void handleCliLine(const char *line) {
  if (line == nullptr || line[0] == '\0') {
    return;
  }

  if (strcmp(line, "help") == 0) {
    printHelp();
    return;
  }
  if (strcmp(line, "menu") == 0) {
    g_face.showMenu();
    return;
  }
  if (strcmp(line, "neutral") == 0) {
    g_motion.stopToNeutral();
    g_face.showMotion(0);
    return;
  }
  if (strcmp(line, "status") == 0) {
    printStatus();
    return;
  }
  if (strncmp(line, "persona", 7) == 0) {
    const char *arg = line + 7;
    while (*arg == ' ') {
      ++arg;
    }
    if (*arg == '\0') {
      g_face.setPersona(g_face.persona() == PERSONA_MALE ? PERSONA_FEMALE
                                                         : PERSONA_MALE);
    } else if (strcasecmp(arg, "male") == 0) {
      g_face.setPersona(PERSONA_MALE);
    } else if (strcasecmp(arg, "female") == 0) {
      g_face.setPersona(PERSONA_FEMALE);
    } else {
      Serial.println(F("usage: persona [male|female]"));
    }
    return;
  }
  if (strncmp(line, "theme", 5) == 0) {
    const char *arg = line + 5;
    while (*arg == ' ') {
      ++arg;
    }
    if (*arg == '\0') {
      g_face.setTheme(g_face.theme() == THEME_DARK ? THEME_LIGHT : THEME_DARK);
    } else if (strcasecmp(arg, "dark") == 0) {
      g_face.setTheme(THEME_DARK);
    } else if (strcasecmp(arg, "light") == 0) {
      g_face.setTheme(THEME_LIGHT);
    } else {
      Serial.println(F("usage: theme [dark|light]"));
    }
    return;
  }
  if (strncmp(line, "pose", 4) == 0) {
    Pose target{};
    const int matched = sscanf(line + 4, " %f,%f,%f,%f,%f", &target.deg[0],
                               &target.deg[1], &target.deg[2], &target.deg[3],
                               &target.deg[4]);
    if (matched != JOINT_COUNT) {
      Serial.println(F("usage: pose <base,lower,pitch,upper,head>"));
      return;
    }
    g_motion.moveToPose(target, 600);
    return;
  }

  uint8_t preset_index = 0;
  if (line[0] >= '0' && line[0] <= '9' && line[1] == '\0') {
    preset_index = static_cast<uint8_t>(line[0] - '0');
    runPreset(preset_index);
    return;
  }
  if (parsePresetIndex(line, &preset_index)) {
    runPreset(preset_index);
    return;
  }

  Serial.println(F("Unknown command (try help)"));
}

void pollSerialCli() {
  while (Serial.available() > 0) {
    const char ch = static_cast<char>(Serial.read());
    if (ch == '\r') {
      continue;
    }
    if (ch == '\n') {
      g_line_buf[g_line_len] = '\0';
      handleCliLine(g_line_buf);
      g_line_len = 0;
      continue;
    }
    if (g_line_len < sizeof(g_line_buf) - 1) {
      g_line_buf[g_line_len++] = ch;
    }
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(300);

  const bool fs_ok = LittleFS.begin(true);
  (void)fs_ok;

  g_motion.begin();
  g_face.begin();

  printBanner(fs_ok);
}

void loop() {
  const uint32_t now = millis();
  g_motion.update(now);

  const TouchEvent ev =
      g_face.update(now, g_motion.currentPose(), g_motion.isPlaying());

  if (ev.tapped && ev.preset_index >= 0 && g_face.mode() == UI_MENU) {
    runPreset(static_cast<uint8_t>(ev.preset_index));
  } else if (ev.tapped && ev.exit_playing) {
    g_face.showMenu();
  }

  pollSerialCli();
}
#include "motion_player.h"

#include <ESP32PWM.h>
#include <ESP32Servo.h>
#include <math.h>
#include <string.h>

namespace {

constexpr Pose kNeutralPose = {{0.0f, 0.0f, 0.0f, 0.0f, 0.0f}};

float clampf(float v, float lo, float hi) {
  if (v < lo) {
    return lo;
  }
  if (v > hi) {
    return hi;
  }
  return v;
}

float lerpf(float a, float b, float t) { return a + (b - a) * t; }

}  // namespace

#if TIM_SERVOS_ENABLED
static Servo g_servos[JOINT_COUNT];
#endif

void MotionPlayer::begin() {
#if TIM_SERVOS_ENABLED
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  for (uint8_t i = 0; i < JOINT_COUNT; ++i) {
    g_servos[i].setPeriodHertz(50);
    g_servos[i].attach(kJointConfigs[i].pin, kJointConfigs[i].min_us,
                       kJointConfigs[i].max_us);
  }
#endif

  current_pose_ = kNeutralPose;
  applyPoseToServos(current_pose_);
  playing_ = false;
  active_preset_index_ = -1;
  active_frames_ = nullptr;
  active_frame_count_ = 0;
  next_frame_index_ = 0;
  last_tick_ms_ = 0;
}

bool MotionPlayer::play(uint8_t preset_index) {
  if (preset_index >= PRESET_COUNT) {
    return false;
  }
  const MotionPreset &preset = kMotionPresets[preset_index];
  if (preset.frame_count == 0 || preset.frames == nullptr) {
    return false;
  }

  active_preset_index_ = static_cast<int8_t>(preset_index);
  active_frames_ = preset.frames;
  active_frame_count_ = preset.frame_count;
  next_frame_index_ = 0;
  playing_ = true;

  const uint32_t now = millis();
  beginSegment(active_frames_[0].pose, active_frames_[0].duration_ms, now);
  next_frame_index_ = 1;
  return true;
}

bool MotionPlayer::playById(const char *id) {
  if (id == nullptr) {
    return false;
  }
  for (uint8_t i = 0; i < PRESET_COUNT; ++i) {
    if (strcmp(kMotionPresets[i].id, id) == 0) {
      return play(i);
    }
  }
  return false;
}

void MotionPlayer::moveToPose(const Pose &target, uint16_t duration_ms) {
  active_preset_index_ = -1;
  active_frames_ = nullptr;
  active_frame_count_ = 0;
  next_frame_index_ = 0;
  playing_ = true;
  beginSegment(target, duration_ms, millis());
}

void MotionPlayer::stopToNeutral(uint16_t duration_ms) {
  moveToPose(kNeutralPose, duration_ms);
}

void MotionPlayer::update(uint32_t now_ms) {
  if (!playing_) {
    return;
  }
  if (last_tick_ms_ != 0 && (now_ms - last_tick_ms_) < SERVO_TICK_MS) {
    return;
  }
  last_tick_ms_ = now_ms;

  const float t = easedProgress(now_ms);
  Pose posed{};
  for (uint8_t i = 0; i < JOINT_COUNT; ++i) {
    posed.deg[i] = lerpf(segment_start_.deg[i], segment_target_.deg[i], t);
  }
  current_pose_ = posed;
  applyPoseToServos(current_pose_);

  if (t >= 1.0f) {
    current_pose_ = segment_target_;
    applyPoseToServos(current_pose_);
    advanceSegment(now_ms);
  }
}

bool MotionPlayer::isPlaying() const { return playing_; }

int8_t MotionPlayer::activePresetIndex() const { return active_preset_index_; }

const Pose &MotionPlayer::currentPose() const { return current_pose_; }

void MotionPlayer::beginSegment(const Pose &target, uint16_t duration_ms,
                                uint32_t now_ms) {
  segment_start_ = current_pose_;
  segment_target_ = target;
  segment_duration_ms_ = duration_ms < 1 ? 1 : duration_ms;
  segment_start_ms_ = now_ms;
}

void MotionPlayer::advanceSegment(uint32_t now_ms) {
  if (active_frames_ != nullptr && next_frame_index_ < active_frame_count_) {
    const Keyframe &kf = active_frames_[next_frame_index_];
    beginSegment(kf.pose, kf.duration_ms, now_ms);
    ++next_frame_index_;
    return;
  }

  playing_ = false;
  active_preset_index_ = -1;
  active_frames_ = nullptr;
  active_frame_count_ = 0;
  next_frame_index_ = 0;
}

float MotionPlayer::easedProgress(uint32_t now_ms) const {
  if (segment_duration_ms_ == 0) {
    return 1.0f;
  }
  float t = static_cast<float>(now_ms - segment_start_ms_) /
            static_cast<float>(segment_duration_ms_);
  t = clampf(t, 0.0f, 1.0f);
  return 0.5f * (1.0f - cosf(static_cast<float>(M_PI) * t));
}

uint16_t MotionPlayer::degreesToMicroseconds(uint8_t joint, float deg) const {
  const JointConfig &cfg = kJointConfigs[joint];
  float angle = cfg.invert ? -deg : deg;
  angle += cfg.trim_deg;
  angle = clampf(angle, cfg.min_deg, cfg.max_deg);

  const float half_span_us =
      static_cast<float>(cfg.max_us - cfg.min_us) * 0.5f;
  float us = static_cast<float>(cfg.center_us) +
             (angle / 90.0f) * half_span_us;
  us = clampf(us, static_cast<float>(cfg.min_us),
              static_cast<float>(cfg.max_us));
  return static_cast<uint16_t>(us + 0.5f);
}

void MotionPlayer::applyPoseToServos(const Pose &pose) {
#if TIM_SERVOS_ENABLED
  for (uint8_t i = 0; i < JOINT_COUNT; ++i) {
    const uint16_t pulse = degreesToMicroseconds(i, pose.deg[i]);
    g_servos[i].writeMicroseconds(pulse);
  }
#else
  (void)pose;
#endif
}
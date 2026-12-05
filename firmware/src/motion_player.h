#pragma once

#include <Arduino.h>

#include "motions.h"
#include "tim_config.h"

class MotionPlayer {
 public:
  void begin();
  bool play(uint8_t preset_index);
  bool playById(const char *id);
  void moveToPose(const Pose &target, uint16_t duration_ms);
  void stopToNeutral(uint16_t duration_ms = 500);
  void update(uint32_t now_ms);
  bool isPlaying() const;
  int8_t activePresetIndex() const;
  const Pose &currentPose() const;

 private:
  void beginSegment(const Pose &target, uint16_t duration_ms, uint32_t now_ms);
  void advanceSegment(uint32_t now_ms);
  float easedProgress(uint32_t now_ms) const;
  void applyPoseToServos(const Pose &pose);
  uint16_t degreesToMicroseconds(uint8_t joint, float deg) const;

  Pose current_pose_{};
  Pose segment_start_{};
  Pose segment_target_{};
  uint16_t segment_duration_ms_ = 0;
  uint32_t segment_start_ms_ = 0;
  uint32_t last_tick_ms_ = 0;

  const Keyframe *active_frames_ = nullptr;
  uint8_t active_frame_count_ = 0;
  uint8_t next_frame_index_ = 0;
  int8_t active_preset_index_ = -1;
  bool playing_ = false;
};
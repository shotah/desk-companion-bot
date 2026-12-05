#pragma once

#include "tim_config.h"

struct Pose {
  float deg[JOINT_COUNT];
};

struct Keyframe {
  Pose pose;
  uint16_t duration_ms;
};

enum ExpressionStyle : uint8_t {
  EXPR_NEUTRAL = 0,
  EXPR_LOOK,
  EXPR_CURIOUS,
  EXPR_HAPPY,
  EXPR_DANCE,
  EXPR_SLEEPY,
};

struct MotionPreset {
  const char *id;
  const char *label;
  const char *gif_path;
  uint16_t accent_rgb565;
  ExpressionStyle fallback_expr;
  const Keyframe *frames;
  uint8_t frame_count;
};

namespace {

constexpr Pose kPoseNeutral = {{0.0f, 0.0f, 0.0f, 0.0f, 0.0f}};

static const Keyframe kNeutralFrames[] = {
    {kPoseNeutral, 500},
};

static const Keyframe kLookFrames[] = {
    {kPoseNeutral, 350},
    {{-32.0f, 0.0f, 0.0f, 0.0f, -38.0f}, 750},
    {{32.0f, 0.0f, 0.0f, 0.0f, 38.0f}, 750},
    {{-18.0f, 0.0f, 0.0f, 0.0f, -22.0f}, 500},
    {kPoseNeutral, 600},
};

static const Keyframe kLeanFrames[] = {
    {kPoseNeutral, 300},
    {{12.0f, 22.0f, -6.0f, -22.0f, 28.0f}, 850},
    {{0.0f, 10.0f, 4.0f, -10.0f, 12.0f}, 500},
    {{-10.0f, -22.0f, -6.0f, 22.0f, -26.0f}, 850},
    {{0.0f, -10.0f, 4.0f, 10.0f, -12.0f}, 500},
    {kPoseNeutral, 650},
};

static const Keyframe kBowFrames[] = {
    {kPoseNeutral, 350},
    {{0.0f, 8.0f, 24.0f, -6.0f, 0.0f}, 700},
    {{0.0f, 8.0f, 26.0f, -6.0f, 0.0f}, 450},
    {{0.0f, 4.0f, 12.0f, -3.0f, 0.0f}, 550},
    {kPoseNeutral, 650},
};

static const Keyframe kDanceFrames[] = {
    {kPoseNeutral, 250},
    {{8.0f, 18.0f, 8.0f, -18.0f, 20.0f}, 280},
    {{-6.0f, -20.0f, -6.0f, 20.0f, -24.0f}, 280},
    {{10.0f, 22.0f, 10.0f, -22.0f, 22.0f}, 280},
    {{-8.0f, -18.0f, -8.0f, 18.0f, -20.0f}, 280},
    {{6.0f, 14.0f, 6.0f, -14.0f, 16.0f}, 280},
    {{0.0f, 0.0f, 4.0f, 0.0f, 8.0f}, 350},
    {kPoseNeutral, 500},
};

static const Keyframe kSleepyFrames[] = {
    {kPoseNeutral, 400},
    {{0.0f, 12.0f, -18.0f, -10.0f, -8.0f}, 1200},
    {{0.0f, 14.0f, -22.0f, -12.0f, -10.0f}, 900},
    {{0.0f, 10.0f, -16.0f, -8.0f, -6.0f}, 800},
    {{0.0f, 4.0f, -8.0f, -4.0f, 0.0f}, 1000},
    {kPoseNeutral, 700},
};

// Viewer-left: +X / base+head negative yaw (flip via JointConfig.invert if wired
// opposite).
static const Keyframe kLookLeftFrames[] = {
    {kPoseNeutral, 200},
    {{-22.0f, 0.0f, 0.0f, 0.0f, -38.0f}, 450},
    {{-22.0f, 0.0f, 0.0f, 0.0f, -38.0f}, 1000},
    {kPoseNeutral, 550},
};

static const Keyframe kLookRightFrames[] = {
    {kPoseNeutral, 200},
    {{22.0f, 0.0f, 0.0f, 0.0f, 38.0f}, 450},
    {{22.0f, 0.0f, 0.0f, 0.0f, 38.0f}, 1000},
    {kPoseNeutral, 550},
};

static const Keyframe kLeanLeftFrames[] = {
    {kPoseNeutral, 200},
    {{0.0f, -24.0f, 0.0f, 18.0f, -12.0f}, 500},
    {{0.0f, -24.0f, 0.0f, 18.0f, -12.0f}, 1000},
    {kPoseNeutral, 550},
};

static const Keyframe kLeanRightFrames[] = {
    {kPoseNeutral, 200},
    {{0.0f, 24.0f, 0.0f, -18.0f, 12.0f}, 500},
    {{0.0f, 24.0f, 0.0f, -18.0f, 12.0f}, 1000},
    {kPoseNeutral, 550},
};

}  // namespace

constexpr uint8_t PRESET_COUNT = 10;

static const MotionPreset kMotionPresets[PRESET_COUNT] = {
    {"neutral", "Neutral", "/gifs/neutral.gif", 0x4A69, EXPR_NEUTRAL, kNeutralFrames,
     static_cast<uint8_t>(sizeof(kNeutralFrames) / sizeof(kNeutralFrames[0]))},
    {"look", "Look Around", "/gifs/look.gif", 0x2D7F, EXPR_LOOK, kLookFrames,
     static_cast<uint8_t>(sizeof(kLookFrames) / sizeof(kLookFrames[0]))},
    {"lean", "Curious Lean", "/gifs/lean.gif", 0xFD20, EXPR_CURIOUS, kLeanFrames,
     static_cast<uint8_t>(sizeof(kLeanFrames) / sizeof(kLeanFrames[0]))},
    {"bow", "Bow", "/gifs/bow.gif", 0x9CD3, EXPR_HAPPY, kBowFrames,
     static_cast<uint8_t>(sizeof(kBowFrames) / sizeof(kBowFrames[0]))},
    {"dance", "Wiggle Dance", "/gifs/dance.gif", 0xF81F, EXPR_DANCE, kDanceFrames,
     static_cast<uint8_t>(sizeof(kDanceFrames) / sizeof(kDanceFrames[0]))},
    {"sleepy", "Sleepy", "/gifs/sleepy.gif", 0x39E7, EXPR_SLEEPY, kSleepyFrames,
     static_cast<uint8_t>(sizeof(kSleepyFrames) / sizeof(kSleepyFrames[0]))},
    {"look_left", "Look Left", "/gifs/look_left.gif", 0x05FF, EXPR_LOOK,
     kLookLeftFrames,
     static_cast<uint8_t>(sizeof(kLookLeftFrames) / sizeof(kLookLeftFrames[0]))},
    {"look_right", "Look Right", "/gifs/look_right.gif", 0xFB60, EXPR_LOOK,
     kLookRightFrames,
     static_cast<uint8_t>(sizeof(kLookRightFrames) / sizeof(kLookRightFrames[0]))},
    {"lean_left", "Lean Left", "/gifs/lean_left.gif", 0x47E0, EXPR_CURIOUS,
     kLeanLeftFrames,
     static_cast<uint8_t>(sizeof(kLeanLeftFrames) / sizeof(kLeanLeftFrames[0]))},
    {"lean_right", "Lean Right", "/gifs/lean_right.gif", 0xF813, EXPR_CURIOUS,
     kLeanRightFrames,
     static_cast<uint8_t>(sizeof(kLeanRightFrames) / sizeof(kLeanRightFrames[0]))},
};
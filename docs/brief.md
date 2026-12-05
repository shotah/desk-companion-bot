# Project: TIM — Articulated Desktop AI Companion

## 1. Objective

Design and prototype a small, 3D-printed, articulated desktop companion for an AI agent.

The device is a physical embodiment of an AI assistant. It should be capable of expressive body language: looking around, leaning, bowing, turning toward the user, and dancing.

The design should prioritize:
- Organic, approachable appearance.
- Smooth, expressive movement.
- Concealed servo motors and wiring.
- Modular, replaceable mechanical joints.
- Minimal weight in the upper assembly.
- Practical FDM 3D printing.
- Easy assembly and maintenance.

This is a functional mechanical design project, not just a visual model.

Use FreeCAD for dimensionally accurate mechanical components and assemblies. Use Blender for visual exploration, exterior styling, and presentation renders.

## 2. Available Hardware

### Actuators

Available: approximately 20 × MG90S micro servos.

These are conventional single-axis positional servos with:
- Rectangular servo body.
- Mounting tabs.
- Rotating output shaft.
- Interchangeable servo horns.
- Approximately 180-degree nominal positional range (actual usable travel must be verified).

Important:
- Measure the actual servos before finalizing mounts.
- Do not assume all advertised MG90S dimensions are identical.
- Design mechanical travel stops.
- Do not use the servo output shaft as the sole structural support for a joint.
- Prefer a supported pivot on the opposite side of the joint.

### Controller and display

Preferred: LilyGO T-Display S3 AMOLED.

This will serve as both:
- The primary ESP32-S3 controller.
- The creature's face/display.

The display should be mounted as the head, facing forward.

The Waveshare ESP32-S3 Touch LCD 1.85C is also available as an alternative, but the LilyGO is preferred for its compact form factor.

Do not design around removing the display or modifying the PCB. Prefer a removable protective mounting cradle.

### Additional hardware
- ESP32 development boards.
- 8×8 LED matrix (optional, not required for v1).
- Separate regulated servo power supply.
- Wiring and connectors.

## 3. Mechanical Architecture

The proposed design has FIVE servos, arranged vertically.

From bottom to top:

### Servo 1 — Base rotation (Yaw)

Rotates the entire articulated creature left and right.

Requirements:
- Mounted inside or immediately above the weighted base.
- Supports the entire upper assembly.
- Provides approximately ±45 degrees of useful movement initially.
- Must have a mechanically supported rotating platform.
- Keep the center of gravity as low as practical.

### Servo 2 — Lower neck lateral movement

Controls left/right bending of the lower neck.

Requirements:
- Single-axis rotation.
- Its bending axis should be parallel to the upper lateral joint.
- Designed as a reusable joint module.
- Conceal the servo body within the exterior housing.

### Servo 3 — Neck pitch

Controls forward/backward bending.

Requirements:
- Its rotation axis should be perpendicular to the lateral bending axes.
- Allows the creature to bow, lean forward, and lean backward.
- Must accommodate the mechanical geometry of the adjoining segments.

### Servo 4 — Upper neck lateral movement

A second left/right bending joint.

This is important: the two lateral joints work together to create a curved spine rather than a single pivoting neck.

Possible poses:
- Both joints left: smooth left lean.
- Both joints right: smooth right lean.
- Opposite directions: S-shaped posture.
- Independent interpolation: organic movement.

The lower and upper lateral joints should have parallel effective rotation axes, even though the pitch joint sits between them.

### Servo 5 — Head rotation (Yaw)

Rotates the display/head independently of the neck.

Requirements:
- Allows the creature to look left and right.
- Keep the head assembly as light as possible.
- Support the head mechanically rather than relying exclusively on the servo output shaft.
- Keep display wiring protected through the neck.

## 4. Initial Physical Proportions

Use these as starting targets, not fixed requirements.

| Component | Initial target |
|---|---:|
| Base diameter | 70–90 mm |
| Lower neck segment | ~40 mm |
| Middle neck segment | ~35 mm |
| Upper neck segment | ~30 mm |
| Head height | 65–80 mm |
| Total height | Approximately 200–250 mm |

The exact proportions should be adjusted based on:
- Actual servo dimensions.
- Servo horn geometry.
- Joint travel.
- Structural strength.
- Cable routing.
- Head weight and center of gravity.

Avoid unnecessarily long lever arms.

## 5. Mechanical Joint Design

This is the most important part of the project.

Develop two reusable joint designs:

**A. Lateral bending joint**
- MG90S servo concealed inside the housing.
- Servo body rigidly mounted to the lower segment.
- Horn drives the upper segment.
- Opposing mechanical pivot supports the joint.
- Replaceable servo mounting insert.
- Mechanical stops to prevent excessive travel.

**B. Pitch bending joint**
- Similar construction, but rotated 90 degrees relative to the lateral joint.
- Must accommodate the intersecting mechanical geometry without collisions.

The exterior should eventually be smooth and organic, hiding the underlying mechanical structure.

Prefer:
- Rounded segment shells.
- Minimal visible gaps.
- Removable covers.
- Internal cable passages.
- Standardized screw sizes.
- Captive nuts or heat-set inserts where appropriate.

Do not make the servo horn the only load-bearing component.

## 6. Exterior Design Direction

The intended appearance is an expressive little creature rather than an industrial robot.

Think:
- Smooth, rounded body segments.
- A compact weighted base.
- A slightly oversized head.
- AMOLED display as the face.
- Minimal visible mechanical hardware.
- No exposed servo wiring.

The display should be integrated into a removable head enclosure.

The head should have enough internal space for the LilyGO PCB, display mounting, USB access, and cable routing.

Do not prioritize cosmetic detail until the mechanical assembly works.

## 7. Electronics and Wiring Considerations

The ESP32-S3 will control all five servo signals.

Requirements:
- Identify available GPIO pins on the exact LilyGO board revision.
- Avoid display-reserved pins.
- Confirm PWM availability.
- Keep servo power independent of the ESP32 supply.
- Common ground between servo power and controller.
- Plan for five servo signal wires.
- Allow for cable movement through articulated sections.
- Consider a PCA9685 controller only if direct GPIO becomes inconvenient.

The base should contain:
- Servo power input.
- Power regulation as required.
- Wiring distribution.
- Optional power switch.
- USB access where practical.

Do not finalize electronics packaging until the actual board pinout and dimensions have been verified.

## 8. Software / AI Integration

The mechanical design should support a local device controller.

The AI should not directly control individual PWM values.

Instead, expose higher-level actions:

- look(direction)
- lean(direction)
- bow()
- return_to_neutral()
- gesture(name)
- dance(name)
- express(emotion)

The local controller handles:
- Servo interpolation.
- Position limits.
- Timing.
- Coordinated movement.
- Display expressions.
- Idle animation.
- Safe behavior on connection loss.

The device will eventually be controlled through an MCP server connected to the AI agent hosted remotely.

The physical device should remain functional when disconnected from the network.

## 9. CAD Deliverables

Work incrementally.

### Phase 1 — Hardware verification
1. Identify the exact MG90S servo dimensions.
2. Identify the LilyGO board dimensions and mounting holes.
3. Identify display dimensions and orientation.
4. Establish a coordinate system for the mechanical assembly.
5. Document verified measurements and assumptions.

### Phase 2 — Mechanical prototype
Create:
- MG90S servo reference model.
- Standardized lateral joint.
- Standardized pitch joint.
- Base yaw assembly.
- Head yaw assembly.
- Basic segment housings.

Build a complete mechanical assembly with simplified exterior geometry.

Validate:
- Servo accessibility.
- Horn clearance.
- Joint range.
- Mechanical interference.
- Structural support.
- Wiring passages.

### Phase 3 — Printable assembly
Produce:
- Individual STL files.
- Editable FreeCAD source files.
- Complete assembly.
- Assembly instructions.
- Fastener list.
- Parts list.

Design parts for practical FDM printing. Avoid unnecessary supports and difficult internal geometries.

Use separate shells and mounting inserts wherever this makes assembly easier.

### Phase 4 — Appearance
Once the mechanism is validated:
- Develop smooth exterior shells.
- Design the AMOLED head enclosure.
- Design the weighted base.
- Produce Blender renders.
- Produce an exploded assembly view.

## 10. Design Philosophy

Do not attempt to solve everything at once.

The first milestone is a functioning articulated skeleton.

Prioritize mechanical correctness over appearance.

Do not invent dimensions when measurements can be obtained from the hardware.

Do not assume a servo has unlimited rotation.

Do not generate a decorative model that cannot physically accommodate the motors.

Where a design decision is uncertain, present alternatives and explain the trade-offs.

The final result should be a practical, printable, repairable desktop companion that can eventually serve as a reusable physical embodiment for AI Gantry.

**Initial goal: Five servos, one AMOLED face, one expressive little creature.**
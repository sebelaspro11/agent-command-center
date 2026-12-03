# Motion and floor system — OSINT Command Centre

How the 3D floor is laid out, how the agents move, and where to tune it.

## Motion thesis

Written before implementation, per the Impeccable `animate` guidance.

- **Focal moment:** the task handoff. When an agent's status changes, the analyst
  moves through an eased posture transition rather than snapping between poses.
  A state change should read as a person responding, not a mesh being teleported.
- **Continuity:** two walkers use the central aisle and the right-hand perimeter
  aisle, so the room reads as staffed. A command centre where nobody ever leaves
  their chair reads as a diagram.
- **Feedback:** the desk LED strip, screen glow, floor halo and nameplate carry
  state. Motion never contradicts them.
- **Budget:** eight seated analysts at a few damped scalars per frame plus two
  walkers. No post-processing, no per-frame allocation in the animation loops.

## Floor plan

The floor is a shallow fan, not a grid. Desks converge toward the centre of the
video wall, which is how an operations floor is normally laid out around a
shared display.

```
                    video wall
   SOCMINT      DARK WEB   COLLECTION      VERIFICATION
        \          \       /          /
                 COMMAND (raised dais)
        /          /       \          \
   ANALYSIS        KNOWLEDGE GRAPH      REPORTING

              [central aisle]        [perimeter aisle]
```

- **Command dais:** a 2.34 m platform at the back of the floor. The lead sits
  above the specialist rows, which gives the desk a sightline over the floor and
  makes the chain of command legible from the camera.
- **Analyst rows:** four desks near the video wall, three in the forward row.
  Outer desks fan inward by `x * 0.028` radians.
- **Aisles:** a central aisle between the rows and a right-hand perimeter aisle
  used by the second walker. Both are clear of desk and chair footprints.
- **Briefing room:** a glass-walled room on the right side of the floor, with a
  meeting table, chairs, wall display and coffee counter. It is off the default
  camera framing, but visible when the camera orbits right.
- **Break counter:** in the visible right foreground, so the open floor has a
  human purpose rather than reading as empty stage.

## Files

| File | Role |
|---|---|
| `src/lib/motion.js` | Damping, spring, typing/blink/stretch envelopes, `prefers-reduced-motion` |
| `src/lib/roster.js` | Role appearance, behaviour, desk positions |
| `src/components/Worker.jsx` | Seated analyst: pose state machine, face, hands, posture |
| `src/components/Walker.jsx` | Standing analyst: planted gait, carried props, pauses |
| `src/components/Workstation.jsx` | Desk, monitors, chair, screen content, cable tray, PC |
| `src/components/Facility.jsx` | Carpet, walls, video wall, dais, briefing room, racks, clock |
| `src/components/SoftShadow.jsx` | Shared radial-gradient contact shadow |
| `src/components/Glow.jsx` | Shared additive screen/floor spill |
| `src/components/Scene3D.jsx` | Routes, status wiring, IBL, lighting, camera |

## Why exponential damping, not lerp

The original code used `THREE.MathUtils.lerp(current, target, dt * 3)`. That is
frame-rate dependent: the same scene settles at a different speed on 30 Hz and
144 Hz hardware. `damp()` uses `1 - exp(-lambda * dt)`, which converges in the
same wall-clock time regardless of frame rate.

| Lambda | Settles in | Used for |
|---|---|---|
| 3.2 | ~700 ms | Hand-to-chin reach |
| 4.2-4.5 | ~450 ms | Torso lean, arm reach, torso follow |
| 6 | ~400 ms | Walker heading turn |
| 7 | ~300 ms | Head pitch, walker gait amplitude ease-in/out |

## Seated pose targets

```
state      lean    headPitch  armReach  chin  typing
IDLE        0.02      0.02      -0.163     0      0
THINKING   -0.10     -0.08      -0.163     1      0
WORKING     0.16      0.16      -0.227     0      1
```

`lean` is torso pitch (positive = toward the screen). `chin` blends the right
arm up to the chin for the thinking pose. To make a pose stronger, change the
number; the transition timing is handled by the lambda values above.

Additional live layers:

- **Blink:** a 160 ms scale-y squash of an eye group, on a per-seed period of
  4.2-6.7 s.
- **Stretch:** idle analysts ease back and raise their arms for ~3.4 s every
  24-31 s. It is suppressed while `WORKING` or `THINKING`, so it cannot read as
  the agent leaving the desk.
- **Torso follow:** the chest takes 26% of the head yaw, so the head does not
  swivel on a fixed torso.
- **Weight shift and breathing** stay as before; amplitudes drop to 25% under
  `prefers-reduced-motion`.

## Typing is a burst envelope, not a sine

A constant sine reads as a machine. `typingEnvelope()` produces runs with pauses
(~65% active, easing in and out), with a different rhythm per analyst via the
`seed`. Working analysts type at their role's `typeRate`; idle ones at 5.5 rad/s
with half amplitude.

## Walk cycle

The gait is a four-phase cycle: contact, passing, contact, passing.

- **Hips:** `sin(p) * amp`, left and right opposite.
- **Knees:** bend through the swing, not the stance:
  `max(0, cos(p)) * amp * 1.28` (left), mirrored for the right.
- **Ankles:** toes up before contact, down at toe-off:
  `-sin(p) * amp * 0.55`.
- **Pelvis and torso:** the chest counter-rotates against the hips and the body
  rises at mid-stance (`0.5 + 0.5 * cos(2p)`), not at the stride extremes.
- **Arms:** counter-swing at 0.78 of leg amplitude, with an elbow bend on the
  forward swing. A carried tablet or folder holds both hands instead.
- **Position:** set directly from the path parameter. Damping the path position
  on top of a constant-speed advance made the feet slide.
- **Pauses:** walkers pause at named segments, keep their heading, and look
  around. Gait amplitude eases to zero instead of snapping.

Walkers speed up when any agent is active (`activeCount > 0`), so the floor
visibly picks up pace when a case is running.

## Appearance

The agents are intentionally stylised low-poly humans, but they now carry the
details that make a figure read as a person rather than a capsule:

- shaped head with ears, brows, nose, mouth, sclera/pupil eyes and blink;
- hair cap plus seeded bun or side-part variants;
- suit jacket in `MeshPhysicalMaterial` with fabric sheen, back yoke and seam,
  belt line, lapels, tie, collar, lanyard and badge;
- shoulder caps, cuffs, palm-and-finger hands;
- role kit: glasses, visor, hood, cap, headset, mic, halo;
- carried tablet or case folder for the walkers;
- soft contact shadows and desk screen spill instead of hard black discs.

Materials use PBR (`MeshStandardMaterial`/`MeshPhysicalMaterial`) and a neutral
`RoomEnvironment` PMREM for reflections. The floor is a generated carpet-tile
canvas texture, not a mirror.

## Lighting and performance

- One `RoomEnvironment` IBL plus a key directional, two low fills and a few
  practical point lights.
- The sixteen per-monitor point lights were removed. Each screen now contributes
  an additive glow quad on the desk, which gives the same pool of light for one
  transparent draw per desk.
- Point lights use physical candela values and `decay={2}`.
- Contact shadows are one shared radial-gradient texture, not a shadow-map pass.
- `renderer.info` was not used for a formal before/after frame-time comparison;
  see known limits.

## Reduced motion

`useReducedMotion()` reads `prefers-reduced-motion`. When set:

- oscillation amplitudes drop to 25% (breathing, sway, typing),
- walk cycle swing drops from 0.50 to 0.24 rad,
- seated stretch is halved,
- posture targets still apply, so state remains legible.

Motion is reduced, not removed — a state change still has to read.

## Verification performed

- `npx vite build` — clean, 581 modules.
- `npx oxlint` — 0 errors; 13 warnings, all the pre-existing
  `only-export-components` / `Robot.jsx` hook class plus the intentional
  `scene.environment` and canvas-texture mutations.
- Headless Chromium (SwiftShader) captures at 1600x1000:
  - overview after the layout rebuild;
  - `?agent=COMMAND` close-up (dais, balustrade, three-screen desk);
  - `?agent=REPORTING`, `?agent=ANALYSIS`, `?agent=VERIFICATION`,
    `?agent=KNOWLEDGE GRAPH` close-ups;
  - forced `WORKING` and `THINKING` states confirmed the typing lean, the
    chin pose and the status colours; the temporary demo hook was removed
    before the final build;
  - reduced-motion capture at 18 s rendered correctly;
  - gait captures at 4 s, 9 s and 15 s showed the two walkers on their routes.
- One real defect found and fixed: the second walker's cross-aisle route ran
  through the front-row chairs. It now uses the right perimeter aisle, with
  clearances checked against the VERIFICATION and REPORTING desk footprints.
- One visual defect found and fixed: a green camera LED under the video wall
  read as a floating dot above the command desk; it was removed.

## Known limits

- Verified under software rendering (SwiftShader) in headless Chromium. Frame
  rate and the feel of the easing on real hardware have not been measured.
- No motion-capture filmstrip review was run; `impeccable motion-capture` needs
  an interactive browser session.
- The two walkers follow fixed routes. They will pass close to each other but
  never collide-avoid.
- The briefing room is outside the default camera framing; it is visible on
  orbit, not in the overview.
- The clock texture is repainted once per second on the main thread; negligible
  at this scale, but it is not animated on the GPU.

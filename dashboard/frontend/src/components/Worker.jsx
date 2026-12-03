import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import { damp, typingEnvelope, blinkEnvelope, stretchEnvelope, useReducedMotion } from "../lib/motion";
import { getProfile } from "../lib/roster";
import SoftShadow from "./SoftShadow";

/**
 * Posture targets per task state. The analyst moves between these with eased
 * transitions instead of snapping, which is what makes a state change read as
 * a person responding rather than a mesh being teleported.
 *
 * armReach / armBend are two-bone IK solutions, not hand-tuned angles. Solved
 * for this rig (upper arm 0.25, forearm 0.23, shoulder at torso-local y=0.14):
 *
 *   WORKING  hand on the keyboard  -> upper -0.227, lower -0.008
 *   IDLE     hands resting on desk -> upper -0.163, lower  0.091
 *   THINKING hand at the chin      -> upper -1.669, lower -0.605
 *
 * The keyboard sits at workstation z=0.16; the worker group is at z=+0.44 and
 * rotated 180 deg, so the hand target is 0.28 forward in worker-local space at
 * y=0.81 (just above the 0.774 key tops). Re-solve if the desk moves.
 */
const POSES = {
  IDLE:     { lean: 0.02, headPitch: 0.02,  armReach: -0.163, armBend: 0.091,  chin: 0, typing: 0 },
  THINKING: { lean: -0.10, headPitch: -0.08, armReach: -0.163, armBend: 0.091,  chin: 1, typing: 0 },
  WORKING:  { lean: 0.16, headPitch: 0.16,  armReach: -0.227, armBend: -0.008, chin: 0, typing: 1 },
};

const CHIN_ARM = { reach: -1.669, bend: -0.605 };

/**
 * A seated intelligence analyst in professional office attire.
 * Suit jacket, collared shirt, tie, lanyard badge. Types when WORKING.
 */

const SKIN_TONES = ["#C68642", "#8D5524", "#E0AC69", "#F1C27D", "#5C3A21", "#D8A47F"];
const HAIR_COLORS = ["#1C1C1C", "#2E1E14", "#4A3222", "#6B4B2A", "#151515", "#3B2A1E"];

export default function Worker({
  status = "IDLE",
  suit: suitProp,
  accent = "#42D6C5",
  seed = 0,
  scale = 1,
  profile = null,
}) {
  // Appearance, wardrobe and movement rhythm all come from the role profile.
  // A worker with no profile still renders — it just gets the neutral default.
  const role = profile || getProfile("UNKNOWN");
  const suit = suitProp || role.suit;
  const shirt = role.shirt || "#E8EDF4";
  const trim = role.trim || accent;
  const kit = role.kit || {};
  const behaviour = role.behaviour || {};

  const rootRef = useRef();
  const torsoRef = useRef();
  const headRef = useRef();
  const leftArmRef = useRef();
  const rightArmRef = useRef();
  const leftForeRef = useRef();
  const rightForeRef = useRef();
  const leftHandRef = useRef();
  const rightHandRef = useRef();
  const badgeLightRef = useRef();
  const haloRef = useRef();
  const eyesRef = useRef();

  const skin = useMemo(() => SKIN_TONES[seed % SKIN_TONES.length], [seed]);
  const hair = useMemo(() => HAIR_COLORS[(seed * 3 + 1) % HAIR_COLORS.length], [seed]);
  const phase = useMemo(() => seed * 0.9, [seed]);

  const working = status === "WORKING";
  const thinking = status === "THINKING";
  const reduced = useReducedMotion();

  // Role behaviour. These bias the shared pose instead of replacing it, so
  // every role still reads as a person at a desk — the difference is posture,
  // how far the head sweeps, and how fast the hands move.
  const leanBias = behaviour.lean != null ? behaviour.lean : 0.16;
  const hunch = behaviour.hunch || 0;
  const typeRate = behaviour.typeRate || 14;
  const scanAmp = behaviour.scan != null ? behaviour.scan : 0.3;
  const glanceAmp = behaviour.glance != null ? behaviour.glance : 0.24;
  const lookUp = Boolean(behaviour.lookUp);

  // Live pose, blended toward the target each frame. Held in a ref so the
  // blend survives re-renders without restarting.
  const poseRef = useRef({
    lean: 0.02,
    headPitch: 0.02,
    headYaw: 0,
    headRoll: 0,
    torsoYaw: 0,
    armReach: -0.163,
    armBend: 0.091,
    armSpread: 0.1,
    chin: 0,
    typing: 0,
  });

  useFrame((state, rawDelta) => {
    const dt = Math.min(rawDelta, 0.05);
    const t = state.clock.elapsedTime + phase;
    const pose = poseRef.current;

    // ---- pose targets -------------------------------------------------
    const target = POSES[status] || POSES.IDLE;

    // Idle analysts stretch every ~25 s. It is a bias on the idle pose, never a
    // replacement, and it is suppressed while a task is running so it cannot
    // read as the agent abandoning the desk.
    const stretch = !working && !thinking ? stretchEnvelope(t, seed) : 0;
    const stretchK = stretch * (reduced ? 0.45 : 1);

    // Working posture is the role's lean plus its hunch: a dark-web analyst
    // sits low over the desk, a link analyst stays upright and looks up.
    const workLean = working ? leanBias + hunch : target.lean - 0.11 * stretchK;
    const pitchTarget = working
      ? target.headPitch + hunch * 1.4
      : thinking && lookUp
        ? -0.24
        : target.headPitch - 0.14 * stretchK;
    const reachTarget = target.armReach + (-2.15 - target.armReach) * stretchK;
    const bendTarget = target.armBend + (-0.55 - target.armBend) * stretchK;

    // Posture slows down; head settles faster. Lambda ~4.5 is a ~450 ms
    // ease-out, which reads as deliberate rather than instant.
    pose.lean = damp(pose.lean, workLean, 4.5, dt);
    pose.armReach = damp(pose.armReach, reachTarget, 4.5, dt);
    pose.armBend = damp(pose.armBend, bendTarget, 4.5, dt);
    pose.armSpread = damp(pose.armSpread, 0.1 + 0.3 * stretchK, 4, dt);
    pose.chin = damp(pose.chin, target.chin, 3.2, dt);
    pose.headPitch = damp(pose.headPitch, pitchTarget, 7, dt);
    pose.typing = damp(pose.typing, target.typing, 5, dt);

    // ---- head: look around, or work the screen -----------------------
    // Idle analysts occasionally glance toward a neighbour; thinking ones
    // scan deliberately; working ones stay on the monitor with tiny drift.
    let yawTarget;
    if (working) {
      yawTarget = Math.sin(t * 0.45) * 0.045;
    } else if (thinking) {
      // Verification sweeps between screens; link work barely moves the head.
      yawTarget = Math.sin(t * 0.75 + phase) * scanAmp;
    } else {
      yawTarget = Math.sin(t * 0.33 + phase) * 0.10;
      const glancePeriod = 11 + (seed % 5);
      const g = t % glancePeriod;
      if (g > glancePeriod - 2.4 && g < glancePeriod - 0.6) {
        const p = (g - (glancePeriod - 2.4)) / 1.8;
        yawTarget += Math.sin(p * Math.PI) * glanceAmp;
      }
    }
    pose.headYaw = damp(pose.headYaw, yawTarget, 5.5, dt);
    // The torso follows a fraction of the head turn. A head that swivels on a
    // fixed chest is the single clearest tell that a figure is a mannequin.
    pose.torsoYaw = damp(pose.torsoYaw, pose.headYaw * 0.26, 4.2, dt);

    const rollTarget = thinking
      ? Math.sin(t * 0.7 + phase) * 0.09
      : working
        ? Math.sin(t * 1.1) * 0.012
        : 0;
    pose.headRoll = damp(pose.headRoll, rollTarget, 5, dt);

    const motionScale = reduced ? 0.25 : 1;

    // ---- apply torso --------------------------------------------------
    if (torsoRef.current) {
      torsoRef.current.rotation.x = pose.lean;
      const breathRate = working ? 2.4 : 1.2;
      const breathe = Math.sin(t * breathRate) * 0.008 * motionScale;
      torsoRef.current.position.y = 0.86 + breathe;
      // Weight shift: people do not sit perfectly still.
      const shift = Math.sin(t * 0.21 + phase * 2) * 0.014 * motionScale;
      torsoRef.current.rotation.z = shift;
      torsoRef.current.position.x = shift * 0.5;
      torsoRef.current.rotation.y = pose.torsoYaw;
    }

    // ---- apply head ---------------------------------------------------
    if (headRef.current) {
      headRef.current.rotation.x = pose.headPitch;
      headRef.current.rotation.y = pose.headYaw - pose.torsoYaw;
      headRef.current.rotation.z = pose.headRoll;
    }

    // ---- blink --------------------------------------------------------
    if (eyesRef.current) {
      const blink = blinkEnvelope(t, seed);
      eyesRef.current.scale.y = 1 - blink * 0.86;
    }

    // ---- arms ---------------------------------------------------------
    if (leftArmRef.current && rightArmRef.current) {
      leftArmRef.current.rotation.x = pose.armReach;
      leftArmRef.current.rotation.z = -pose.armSpread;

      // The thinking pose raises the right hand toward the chin.
      const rightReach = pose.armReach + (CHIN_ARM.reach - pose.armReach) * pose.chin;
      rightArmRef.current.rotation.x = rightReach;
      rightArmRef.current.rotation.z = pose.armSpread + pose.chin * 0.34;
    }

    // ---- hands: typing in bursts, not a constant oscillation ----------
    // A continuous sine reads as a machine. A burst envelope with pauses
    // reads as a person. Reduced motion keeps the rhythm quieter, not gone.
    const workEnv = working ? typingEnvelope(t, seed, true) : 0;
    const idleEnv = !working && !thinking ? typingEnvelope(t * 0.5, seed + 3, true) * 0.5 : 0;
    const typingLevel = Math.max(workEnv, idleEnv) * (working ? pose.typing : 1);

    const keyRate = working ? typeRate : 5.5;
    const amp = 0.11 * typingLevel * motionScale;
    const jab = Math.sin(t * keyRate) * amp;

    if (leftForeRef.current && rightForeRef.current) {
      const rightBend = pose.armBend + (CHIN_ARM.bend - pose.armBend) * pose.chin;
      leftForeRef.current.rotation.x = pose.armBend + jab;
      rightForeRef.current.rotation.x = rightBend - jab * 0.85;
    }
    if (leftHandRef.current && rightHandRef.current) {
      const handLift = 0.016 * typingLevel * motionScale;
      leftHandRef.current.position.z = 0.23 + Math.sin(t * keyRate) * handLift;
      rightHandRef.current.position.z = 0.23 - Math.sin(t * keyRate) * handLift * 0.85;
      leftHandRef.current.position.y = Math.abs(jab) * 0.35;
      rightHandRef.current.position.y = Math.abs(jab) * 0.30;
    }

    // ---- badge --------------------------------------------------------
    if (badgeLightRef.current) {
      badgeLightRef.current.emissiveIntensity = working
        ? 2.0 + Math.sin(t * 6) * 0.5
        : thinking
          ? 1.4 + Math.sin(t * 3) * 0.3
          : 0.55;
    }

    // ---- link halo ----------------------------------------------------
    // A slow orbit, plus a drift in height, so the ring reads as a live graph
    // rather than a decoration pinned to the head.
    if (haloRef.current) {
      haloRef.current.rotation.y = t * 0.55 * motionScale;
      haloRef.current.position.y = 0.30 + Math.sin(t * 1.15) * 0.014 * motionScale;
    }
  });

  return (
    <group ref={rootRef} scale={scale}>
      {/* Contact shadow: soft occlusion instead of a hard black disc. */}
      <SoftShadow position={[0, 0.014, 0.22]} scale={0.82} opacity={0.62} />

      {/* ---------- SEATED LOWER BODY ---------- */}
      {/* Thighs (horizontal, into the desk) */}
      {[-0.11, 0.11].map((x) => (
        <mesh key={`thigh-${x}`} position={[x, 0.50, 0.17]} rotation={[Math.PI / 2, 0, 0]}>
          <capsuleGeometry args={[0.082, 0.30, 4, 10]} />
          <meshStandardMaterial color="#151A26" roughness={0.85} />
        </mesh>
      ))}
      {/* Shins */}
      {[-0.11, 0.11].map((x) => (
        <mesh key={`shin-${x}`} position={[x, 0.27, 0.33]}>
          <capsuleGeometry args={[0.068, 0.30, 4, 10]} />
          <meshStandardMaterial color="#151A26" roughness={0.85} />
        </mesh>
      ))}
      {/* Shoes */}
      {[-0.11, 0.11].map((x) => (
        <RoundedBox key={`shoe-${x}`} args={[0.13, 0.07, 0.24]} radius={0.025} position={[x, 0.045, 0.38]}>
          <meshStandardMaterial color="#0B0E15" roughness={0.4} metalness={0.15} />
        </RoundedBox>
      ))}

      {/* ---------- TORSO (suit jacket) ---------- */}
      <group ref={torsoRef} position={[0, 0.86, 0]}>
        <RoundedBox args={[0.40, 0.46, 0.24]} radius={0.055} smoothness={4}>
          <meshPhysicalMaterial
            color={suit}
            roughness={0.68}
            metalness={0.04}
            sheen={0.42}
            sheenRoughness={0.78}
            sheenColor={trim}
          />
        </RoundedBox>

        {/* Back yoke and centre seam — the side of the jacket the camera sees. */}
        <mesh position={[0, 0.16, -0.121]}>
          <boxGeometry args={[0.34, 0.016, 0.006]} />
          <meshStandardMaterial color={trim} roughness={0.55} transparent opacity={0.5} />
        </mesh>
        <mesh position={[0, -0.05, -0.122]}>
          <boxGeometry args={[0.01, 0.30, 0.006]} />
          <meshStandardMaterial color={trim} roughness={0.55} transparent opacity={0.32} />
        </mesh>
        <mesh position={[0, -0.215, 0]}> 
          <boxGeometry args={[0.40, 0.028, 0.235]} />
          <meshStandardMaterial color="#151A24" roughness={0.72} />
        </mesh>

        {/* Shirt panel */}
        <mesh position={[0, 0.02, 0.121]}>
          <planeGeometry args={[0.15, 0.40]} />
          <meshStandardMaterial color={shirt} roughness={0.9} />
        </mesh>

        {/* Jacket lapels */}
        {[-1, 1].map((s) => (
          <mesh key={`lapel-${s}`} position={[s * 0.085, 0.05, 0.127]} rotation={[0, 0, s * 0.30]}>
            <planeGeometry args={[0.07, 0.34]} />
            <meshStandardMaterial color={suit} roughness={0.6} side={THREE.DoubleSide} />
          </mesh>
        ))}

        {/* Tie — command, reporting and other formal desks only */}
        {kit.tie !== false && (
          <mesh position={[0, 0.03, 0.128]}>
            <planeGeometry args={[0.045, 0.26]} />
            <meshStandardMaterial color={trim} roughness={0.55} />
          </mesh>
        )}

        {/* High collar, for the link-analysis desk */}
        {kit.highCollar && (
          <mesh position={[0, 0.20, 0.118]} rotation={[0.1, 0, 0]}>
            <planeGeometry args={[0.16, 0.10]} />
            <meshStandardMaterial color={suit} roughness={0.8} />
          </mesh>
        )}

        {/* Field vest, for collection */}
        {kit.vest && (
          <group position={[0, 0, 0.128]}>
            {[-1, 1].map((s) => (
              <mesh key={`vest-${s}`} position={[s * 0.10, -0.02, 0]}>
                <planeGeometry args={[0.09, 0.34]} />
                <meshStandardMaterial color="#3A3A2A" roughness={0.9} />
              </mesh>
            ))}
            {[-1, 1].map((s) => (
              <mesh key={`pocket-${s}`} position={[s * 0.10, -0.10, 0.004]}>
                <planeGeometry args={[0.07, 0.07]} />
                <meshStandardMaterial color="#2C2C1F" roughness={0.95} />
              </mesh>
            ))}
            <mesh position={[0, 0.0, 0.002]}>
              <boxGeometry args={[0.035, 0.30, 0.01]} />
              <meshStandardMaterial color="#2C2C1F" roughness={0.95} />
            </mesh>
          </group>
        )}
        {/* Collar */}
        <mesh position={[0, 0.215, 0.115]} rotation={[0.2, 0, 0]}>
          <planeGeometry args={[0.13, 0.06]} />
          <meshStandardMaterial color="#F4F7FB" roughness={0.9} side={THREE.DoubleSide} />
        </mesh>

        {/* Lanyard + badge */}
        <mesh position={[0, 0.16, 0.132]} rotation={[0, 0, 0]}>
          <torusGeometry args={[0.075, 0.006, 6, 14, Math.PI]} />
          <meshStandardMaterial color={trim} roughness={0.6} />
        </mesh>
        <RoundedBox args={[0.075, 0.10, 0.012]} radius={0.008} position={[0, 0.03, 0.14]}>
          <meshStandardMaterial color="#F2F5FA" roughness={0.7} />
        </RoundedBox>
        <mesh ref={badgeLightRef} position={[0, 0.055, 0.148]}>
          <planeGeometry args={[0.05, 0.022]} />
          <meshStandardMaterial color={accent} emissive={accent} emissiveIntensity={1} />
        </mesh>

        {/* Shoulders */}
        {[-1, 1].map((s) => (
          <mesh key={`shoulder-${s}`} position={[s * 0.215, 0.16, 0]}>
            <sphereGeometry args={[0.085, 14, 14]} />
            <meshStandardMaterial color={suit} roughness={0.7} />
          </mesh>
        ))}

        {/* Epaulettes mark the lead's desk */}
        {kit.epaulettes &&
          [-1, 1].map((s) => (
            <mesh key={`epaulette-${s}`} position={[s * 0.215, 0.225, 0]} rotation={[0, 0, s * 0.1]}>
              <boxGeometry args={[0.10, 0.012, 0.06]} />
              <meshStandardMaterial color={trim} emissive={trim} emissiveIntensity={0.35} metalness={0.4} roughness={0.4} />
            </mesh>
          ))}

        {/* ---------- ARMS ---------- */}
        <group ref={leftArmRef} position={[-0.225, 0.14, 0]}>
          <mesh position={[0, -0.01, 0]}>
            <sphereGeometry args={[0.058, 14, 14]} />
            <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={trim} />
          </mesh>
          <mesh position={[0, -0.13, 0]}>
            <capsuleGeometry args={[0.056, 0.20, 4, 10]} />
            <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={trim} />
          </mesh>
          <group ref={leftForeRef} position={[0, -0.25, 0]}>
            <mesh position={[0, 0, 0.10]} rotation={[Math.PI / 2, 0, 0]}>
              <capsuleGeometry args={[0.048, 0.20, 4, 10]} />
              <meshStandardMaterial color={kit.rolledSleeves ? skin : shirt} roughness={0.84} />
            </mesh>
            <mesh position={[0, 0, 0.185]} rotation={[Math.PI / 2, 0, 0]}>
              <cylinderGeometry args={[0.054, 0.054, 0.035, 12, 1, true]} />
              <meshStandardMaterial color={kit.rolledSleeves ? skin : shirt} roughness={0.82} side={THREE.DoubleSide} />
            </mesh>
            <group ref={leftHandRef} position={[0, 0, 0.23]}>
              <RoundedBox args={[0.055, 0.03, 0.07]} radius={0.012} position={[0, 0, 0.02]}>
                <meshStandardMaterial color={skin} roughness={0.72} />
              </RoundedBox>
              {[-0.018, 0, 0.018].map((x) => (
                <mesh key={`lf-${x}`} position={[x, -0.006, 0.06]} rotation={[Math.PI / 2, 0, 0]}>
                  <capsuleGeometry args={[0.007, 0.028, 3, 6]} />
                  <meshStandardMaterial color={skin} roughness={0.74} />
                </mesh>
              ))}
              <mesh position={[0.034, 0.002, 0.026]} rotation={[0, 0.9, 0]}>
                <capsuleGeometry args={[0.008, 0.025, 3, 6]} />
                <meshStandardMaterial color={skin} roughness={0.74} />
              </mesh>
            </group>
          </group>
        </group>

        <group ref={rightArmRef} position={[0.225, 0.14, 0]}>
          <mesh position={[0, -0.01, 0]}>
            <sphereGeometry args={[0.058, 14, 14]} />
            <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={trim} />
          </mesh>
          <mesh position={[0, -0.13, 0]}>
            <capsuleGeometry args={[0.056, 0.20, 4, 10]} />
            <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={trim} />
          </mesh>
          <group ref={rightForeRef} position={[0, -0.25, 0]}>
            <mesh position={[0, 0, 0.10]} rotation={[Math.PI / 2, 0, 0]}>
              <capsuleGeometry args={[0.048, 0.20, 4, 10]} />
              <meshStandardMaterial color={kit.rolledSleeves ? skin : shirt} roughness={0.84} />
            </mesh>
            <mesh position={[0, 0, 0.185]} rotation={[Math.PI / 2, 0, 0]}>
              <cylinderGeometry args={[0.054, 0.054, 0.035, 12, 1, true]} />
              <meshStandardMaterial color={kit.rolledSleeves ? skin : shirt} roughness={0.82} side={THREE.DoubleSide} />
            </mesh>
            <group ref={rightHandRef} position={[0, 0, 0.23]}>
              <RoundedBox args={[0.055, 0.03, 0.07]} radius={0.012} position={[0, 0, 0.02]}>
                <meshStandardMaterial color={skin} roughness={0.72} />
              </RoundedBox>
              {[-0.018, 0, 0.018].map((x) => (
                <mesh key={`rf-${x}`} position={[x, -0.006, 0.06]} rotation={[Math.PI / 2, 0, 0]}>
                  <capsuleGeometry args={[0.007, 0.028, 3, 6]} />
                  <meshStandardMaterial color={skin} roughness={0.74} />
                </mesh>
              ))}
              <mesh position={[-0.034, 0.002, 0.026]} rotation={[0, -0.9, 0]}>
                <capsuleGeometry args={[0.008, 0.025, 3, 6]} />
                <meshStandardMaterial color={skin} roughness={0.74} />
              </mesh>
            </group>
          </group>
        </group>

        {/* ---------- HEAD ---------- */}
        <group ref={headRef} position={[0, 0.36, 0]}>
          <mesh position={[0, -0.03, 0]}>
            <cylinderGeometry args={[0.042, 0.05, 0.08, 12]} />
            <meshStandardMaterial color={skin} roughness={0.85} />
          </mesh>
          <mesh position={[0, 0.075, 0]}>
            <sphereGeometry args={[0.105, 24, 24]} />
            <meshStandardMaterial color={skin} roughness={0.75} />
          </mesh>
          {/* Hair */}
          <mesh position={[0, 0.105, -0.012]} scale={[1.02, 0.85, 1.02]}>
            <sphereGeometry args={[0.107, 20, 20, 0, Math.PI * 2, 0, Math.PI / 1.85]} />
            <meshStandardMaterial color={hair} roughness={0.78} />
          </mesh>
          {seed % 4 === 0 && (
            <mesh position={[0, 0.075, -0.098]} scale={[0.8, 1, 0.8]}>
              <sphereGeometry args={[0.062, 16, 14]} />
              <meshStandardMaterial color={hair} roughness={0.78} />
            </mesh>
          )}
          {seed % 5 === 2 && (
            <mesh position={[-0.045, 0.128, 0.038]} scale={[0.8, 0.42, 0.8]}>
              <sphereGeometry args={[0.07, 14, 12]} />
              <meshStandardMaterial color={hair} roughness={0.78} />
            </mesh>
          )}

          {/* Ears */}
          {[-1, 1].map((s) => (
            <mesh key={`ear-${s}`} position={[s * 0.103, 0.07, 0.005]} scale={[0.42, 1, 0.72]}>
              <sphereGeometry args={[0.035, 10, 10]} />
              <meshStandardMaterial color={skin} roughness={0.72} />
            </mesh>
          ))}

          {/* Eyes: sclera + pupil, in a group so a blink can squash both. */}
          <group ref={eyesRef} position={[0, 0.078, 0]}>
            {[-0.038, 0.038].map((x) => (
              <group key={`eye-${x}`} position={[x, 0, 0.092]}>
                <mesh>
                  <sphereGeometry args={[0.0145, 12, 12]} />
                  <meshStandardMaterial color="#E9EDF2" roughness={0.32} />
                </mesh>
                <mesh position={[0, 0, 0.0075]}>
                  <sphereGeometry args={[0.0074, 10, 10]} />
                  <meshStandardMaterial color="#12161F" roughness={0.18} />
                </mesh>
              </group>
            ))}
          </group>

          {/* Brows, nose and mouth: small, but they stop the head reading as a ball. */}
          {[-0.038, 0.038].map((x) => (
            <mesh key={`brow-${x}`} position={[x, 0.097, 0.096]} rotation={[0.05, 0, x < 0 ? 0.08 : -0.08]}>
              <boxGeometry args={[0.038, 0.008, 0.008]} />
              <meshStandardMaterial color={hair} roughness={0.8} />
            </mesh>
          ))}
          <mesh position={[0, 0.062, 0.101]} scale={[1, 1.25, 1]}>
            <sphereGeometry args={[0.016, 12, 10]} />
            <meshStandardMaterial color={skin} roughness={0.7} />
          </mesh>
          <mesh position={[0, 0.036, 0.099]}>
            <boxGeometry args={[0.034, 0.006, 0.006]} />
            <meshStandardMaterial color="#7A4A3A" roughness={0.82} />
          </mesh>

          {/* ---- ROLE KIT ---- */}
          {/* Glasses: verification, analysis */}
          {kit.glasses && (
            <group position={[0, 0.078, 0.09]}>
              {[-0.038, 0.038].map((x) => (
                <mesh key={`lens-${x}`} position={[x, 0, 0.014]}>
                  <boxGeometry args={[0.054, 0.036, 0.006]} />
                  <meshStandardMaterial color="#16202B" metalness={0.5} roughness={0.2} transparent opacity={0.55} />
                </mesh>
              ))}
              <mesh position={[0, 0.004, 0.014]}>
                <boxGeometry args={[0.032, 0.006, 0.005]} />
                <meshStandardMaterial color="#2A3442" metalness={0.6} roughness={0.3} />
              </mesh>
            </group>
          )}

          {/* Visor: the isolated desk works behind a shield */}
          {kit.visor && (
            <mesh position={[0, 0.08, 0.086]}>
              <boxGeometry args={[0.158, 0.044, 0.008]} />
              <meshStandardMaterial color={trim} emissive={trim} emissiveIntensity={0.75} metalness={0.35} roughness={0.2} />
            </mesh>
          )}

          {/* Hood: dark-web desk */}
          {kit.hood && (
            <mesh position={[0, 0.03, -0.035]}>
              <sphereGeometry args={[0.148, 18, 16, 0, Math.PI * 2, 0, Math.PI / 1.45]} />
              <meshStandardMaterial color={suit} roughness={0.95} side={THREE.DoubleSide} />
            </mesh>
          )}

          {/* Cap: collection */}
          {kit.cap && (
            <group position={[0, 0.132, 0]}>
              <mesh>
                <sphereGeometry args={[0.109, 18, 12, 0, Math.PI * 2, 0, Math.PI / 2.3]} />
                <meshStandardMaterial color={suit} roughness={0.88} />
              </mesh>
              <mesh position={[0, -0.006, 0.088]} rotation={[-0.14, 0, 0]}>
                <boxGeometry args={[0.17, 0.012, 0.10]} />
                <meshStandardMaterial color={suit} roughness={0.88} />
              </mesh>
            </group>
          )}

          {/* Halo: link analysis, a rotating node ring over the head */}
          {kit.halo && (
            <group ref={haloRef} position={[0, 0.30, 0]}>
              <mesh rotation={[Math.PI / 2, 0, 0]}>
                <torusGeometry args={[0.155, 0.006, 6, 40]} />
                <meshStandardMaterial color={trim} emissive={trim} emissiveIntensity={1.1} />
              </mesh>
              {[0, 1, 2, 3, 4].map((i) => {
                const a = (i / 5) * Math.PI * 2;
                return (
                  <mesh key={`node-${i}`} position={[Math.cos(a) * 0.155, 0, Math.sin(a) * 0.155]}>
                    <sphereGeometry args={[0.014, 8, 8]} />
                    <meshStandardMaterial color={trim} emissive={trim} emissiveIntensity={1.6} />
                  </mesh>
                );
              })}
            </group>
          )}
          {/* Headset — desks that listen for the feed wear one */}
          {kit.headphones !== false && (
            <>
              <mesh position={[0, 0.09, 0]} rotation={[0, 0, Math.PI / 2]}>
                <torusGeometry args={[0.115, 0.009, 6, 20, Math.PI]} />
                <meshStandardMaterial color="#20242E" roughness={0.5} metalness={0.4} />
              </mesh>
              {[-1, 1].map((s) => (
                <mesh key={`cup-${s}`} position={[s * 0.108, 0.075, 0]} rotation={[0, 0, Math.PI / 2]}>
                  <cylinderGeometry args={[0.028, 0.028, 0.035, 12]} />
                  <meshStandardMaterial color="#20242E" roughness={0.5} metalness={0.4} />
                </mesh>
              ))}
            </>
          )}
          {kit.mic && (
            <mesh position={[-0.088, 0.055, 0.045]} rotation={[0, 0.7, 0]}>
              <cylinderGeometry args={[0.006, 0.006, 0.06, 6]} />
              <meshStandardMaterial color="#20242E" roughness={0.5} />
            </mesh>
          )}
        </group>
      </group>
    </group>
  );
}

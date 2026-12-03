import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import { damp, dampAngle, blinkEnvelope, useReducedMotion } from "../lib/motion";
import SoftShadow from "./SoftShadow";

const SKIN_TONES = ["#C68642", "#8D5524", "#E0AC69", "#F1C27D", "#5C3A21", "#D8A47F"];
const HAIR_COLORS = ["#1C1C1C", "#2E1E14", "#4A3222", "#6B4B2A", "#151515", "#3B2A1E"];

/**
 * A standing analyst who walks the operations floor between waypoints.
 *
 * The gait is a four-phase cycle: contact, passing, contact, passing. The
 * trailing knee bends through the swing, the ankle rolls from heel strike to
 * toe-off, and the pelvis counter-rotates against the shoulders. Those three
 * details are what separate a walk from two sticks scissoring.
 */
export default function Walker({
  path,
  speed = 0.85,
  suit = "#1B2438",
  accent = "#42D6C5",
  seed = 0,
  scale = 1,
  pauseAt = [],
  carry = null,
}) {
  const rootRef = useRef();
  const pelvisRef = useRef();
  const torsoRef = useRef();
  const headRef = useRef();
  const eyesRef = useRef();
  const leftLegRef = useRef();
  const rightLegRef = useRef();
  const leftShinRef = useRef();
  const rightShinRef = useRef();
  const leftFootRef = useRef();
  const rightFootRef = useRef();
  const leftArmRef = useRef();
  const rightArmRef = useRef();
  const leftForeRef = useRef();
  const rightForeRef = useRef();

  const reduced = useReducedMotion();
  const skin = useMemo(() => SKIN_TONES[seed % SKIN_TONES.length], [seed]);
  const hair = useMemo(() => HAIR_COLORS[(seed * 3 + 1) % HAIR_COLORS.length], [seed]);

  // Route as a loop of points, so the walker never runs out of floor.
  const route = useMemo(() => {
    if (path && path.length >= 2) return path;
    return [
      [-6, 0.5],
      [6, 0.5],
      [6, -2.4],
      [-6, -2.4],
    ];
  }, [path]);

  const state = useRef({
    segment: 0,
    progress: 0,
    heading: 0,
    walkPhase: 0,
    pauseTimer: 0,
    swing: 0,
  });

  useFrame((frame, rawDelta) => {
    const dt = Math.min(rawDelta, 0.05);
    const t = frame.clock.elapsedTime;
    const s = state.current;
    if (!rootRef.current) return;

    const from = route[s.segment % route.length];
    const to = route[(s.segment + 1) % route.length];
    const dx = to[0] - from[0];
    const dz = to[1] - from[1];
    const segLen = Math.hypot(dx, dz) || 1;

    // Pause at named stops, like someone reading a wall display.
    const atStop = pauseAt.includes(s.segment);
    let walking = true;

    if (s.pauseTimer > 0) {
      s.pauseTimer -= dt;
      walking = false;
    } else {
      s.progress += (speed * dt) / segLen;
      if (s.progress >= 1) {
        s.progress = 0;
        s.segment = (s.segment + 1) % route.length;
        if (atStop) s.pauseTimer = 2.8;
      }
    }

    // Set the position directly from the path parameter. Damping the path
    // position on top of a constant-speed advance makes the feet slide.
    const px = from[0] + dx * s.progress;
    const pz = from[1] + dz * s.progress;
    rootRef.current.position.x = px;
    rootRef.current.position.z = pz;

    // Face travel direction. Paused walkers keep their heading.
    const targetHeading = Math.atan2(dx, dz);
    s.heading = dampAngle(s.heading, targetHeading, 6, dt);
    rootRef.current.rotation.y = s.heading;

    // Gait amplitude eases in and out, so starting and stopping are not snaps.
    const targetSwing = walking ? (reduced ? 0.24 : 0.5) : 0;
    s.swing = damp(s.swing, targetSwing, 7, dt);
    const amp = s.swing;

    if (walking) s.walkPhase += dt * (reduced ? 6 : 7.3) * (speed / 0.85);
    const p = s.walkPhase;

    // Hips: left forward while right trails.
    if (leftLegRef.current) leftLegRef.current.rotation.x = Math.sin(p) * amp;
    if (rightLegRef.current) rightLegRef.current.rotation.x = -Math.sin(p) * amp;

    // Knee bends through the swing, not while the foot is planted.
    if (leftShinRef.current) {
      leftShinRef.current.rotation.x = Math.max(0, Math.cos(p)) * amp * 1.28;
    }
    if (rightShinRef.current) {
      rightShinRef.current.rotation.x = Math.max(0, -Math.cos(p)) * amp * 1.28;
    }

    // Ankle: toes up before contact, toes down at toe-off.
    if (leftFootRef.current) leftFootRef.current.rotation.x = -Math.sin(p) * amp * 0.55;
    if (rightFootRef.current) rightFootRef.current.rotation.x = Math.sin(p) * amp * 0.55;

    // Pelvis rises at mid-stance and drops at double support. The old
    // |sin(p)| bob was highest at the stride extremes, which is backwards.
    const bob = walking ? (0.5 + 0.5 * Math.cos(p * 2)) * 0.018 : 0;
    if (torsoRef.current) {
      torsoRef.current.position.y = 0.14 + bob;
      torsoRef.current.rotation.y = walking ? -Math.sin(p) * 0.07 : 0;
      torsoRef.current.rotation.x = walking ? 0.035 : 0;
      torsoRef.current.rotation.z = walking ? Math.sin(p) * 0.015 : 0;
    }
    if (pelvisRef.current) {
      pelvisRef.current.rotation.z = walking ? -Math.sin(p) * 0.02 : 0;
    }

    // Arms: counter-swing at 0.78 of leg amplitude, with a bent elbow on the
    // forward swing. A carried prop holds both hands instead.
    if (leftArmRef.current && rightArmRef.current) {
      if (carry) {
        leftArmRef.current.rotation.x = -0.35;
        rightArmRef.current.rotation.x = -0.35;
        leftArmRef.current.rotation.z = -0.08;
        rightArmRef.current.rotation.z = 0.08;
        if (leftForeRef.current) leftForeRef.current.rotation.x = -1.55;
        if (rightForeRef.current) rightForeRef.current.rotation.x = -1.55;
      } else {
        const armSwing = amp * 0.78;
        leftArmRef.current.rotation.x = -Math.sin(p) * armSwing;
        rightArmRef.current.rotation.x = Math.sin(p) * armSwing;
        leftArmRef.current.rotation.z = -0.04;
        rightArmRef.current.rotation.z = 0.04;
        if (leftForeRef.current) {
          leftForeRef.current.rotation.x = -0.18 - Math.max(0, -Math.sin(p)) * armSwing * 0.7;
        }
        if (rightForeRef.current) {
          rightForeRef.current.rotation.x = -0.18 - Math.max(0, Math.sin(p)) * armSwing * 0.7;
        }
      }
    }

    // Head stays level, glances while paused, and blinks on its own clock.
    if (headRef.current) {
      headRef.current.rotation.x = walking ? -0.02 : 0;
      headRef.current.rotation.y = walking
        ? Math.sin(p * 0.5 + seed) * 0.05
        : Math.sin(t * 0.55 + seed) * 0.32;
    }
    if (eyesRef.current) {
      eyesRef.current.scale.y = 1 - blinkEnvelope(t, seed + 7) * 0.85;
    }
  });

  return (
    <group ref={rootRef} scale={scale} position={[route[0][0], 0, route[0][1]]}>
      <SoftShadow position={[0, 0.014, 0]} scale={0.62} opacity={0.55} />

      {/* legs */}
      <group ref={leftLegRef} position={[-0.11, 0.92, 0]}>
        <mesh position={[0, -0.22, 0]}>
          <capsuleGeometry args={[0.075, 0.30, 4, 10]} />
          <meshStandardMaterial color="#151A26" roughness={0.85} />
        </mesh>
        <group ref={leftShinRef} position={[0, -0.44, 0]}>
          <mesh position={[0, -0.20, 0]}>
            <capsuleGeometry args={[0.062, 0.26, 4, 10]} />
            <meshStandardMaterial color="#151A26" roughness={0.85} />
          </mesh>
          <group ref={leftFootRef} position={[0, -0.40, 0.04]}>
            <RoundedBox args={[0.12, 0.07, 0.24]} radius={0.03} position={[0, 0, 0.04]}>
              <meshStandardMaterial color="#0B0E15" roughness={0.4} metalness={0.15} />
            </RoundedBox>
          </group>
        </group>
      </group>

      <group ref={rightLegRef} position={[0.11, 0.92, 0]}>
        <mesh position={[0, -0.22, 0]}>
          <capsuleGeometry args={[0.075, 0.30, 4, 10]} />
          <meshStandardMaterial color="#151A26" roughness={0.85} />
        </mesh>
        <group ref={rightShinRef} position={[0, -0.44, 0]}>
          <mesh position={[0, -0.20, 0]}>
            <capsuleGeometry args={[0.062, 0.26, 4, 10]} />
            <meshStandardMaterial color="#151A26" roughness={0.85} />
          </mesh>
          <group ref={rightFootRef} position={[0, -0.40, 0.04]}>
            <RoundedBox args={[0.12, 0.07, 0.24]} radius={0.03} position={[0, 0, 0.04]}>
              <meshStandardMaterial color="#0B0E15" roughness={0.4} metalness={0.15} />
            </RoundedBox>
          </group>
        </group>
      </group>

      <group ref={pelvisRef} position={[0, 0.88, 0]}>
        {/* pelvis — bridges the jacket to the legs so there is no waist gap */}
        <RoundedBox args={[0.31, 0.20, 0.22]} radius={0.05}>
          <meshStandardMaterial color="#151A26" roughness={0.85} />
        </RoundedBox>

        {/* torso */}
        <group ref={torsoRef} position={[0, 0.14, 0]}>
          <RoundedBox args={[0.38, 0.46, 0.23]} radius={0.055} smoothness={4}>
            <meshPhysicalMaterial
              color={suit}
              roughness={0.68}
              metalness={0.04}
              sheen={0.4}
              sheenRoughness={0.8}
              sheenColor={accent}
            />
          </RoundedBox>

          {/* back yoke and seam, visible whenever the walker heads for the wall */}
          <mesh position={[0, 0.16, -0.116]}>
            <boxGeometry args={[0.32, 0.016, 0.006]} />
            <meshStandardMaterial color={accent} roughness={0.55} transparent opacity={0.38} />
          </mesh>
          <mesh position={[0, -0.05, -0.117]}>
            <boxGeometry args={[0.01, 0.30, 0.006]} />
            <meshStandardMaterial color={accent} roughness={0.55} transparent opacity={0.24} />
          </mesh>

          {/* shirt + tie */}
          <mesh position={[0, 0.02, 0.117]}>
            <planeGeometry args={[0.14, 0.40]} />
            <meshStandardMaterial color="#E8EDF4" roughness={0.9} />
          </mesh>
          <mesh position={[0, 0.02, 0.123]}>
            <planeGeometry args={[0.042, 0.25]} />
            <meshStandardMaterial color={accent} roughness={0.55} />
          </mesh>
          {/* lapels */}
          {[-1, 1].map((sgn) => (
            <mesh key={sgn} position={[sgn * 0.082, 0.05, 0.122]} rotation={[0, 0, sgn * 0.3]}>
              <planeGeometry args={[0.068, 0.33]} />
              <meshStandardMaterial color={suit} roughness={0.6} side={THREE.DoubleSide} />
            </mesh>
          ))}

          {/* lanyard + badge */}
          <mesh position={[0, 0.16, 0.126]} rotation={[0, 0, 0]}>
            <torusGeometry args={[0.07, 0.005, 6, 14, Math.PI]} />
            <meshStandardMaterial color={accent} roughness={0.6} />
          </mesh>
          <RoundedBox args={[0.07, 0.095, 0.012]} radius={0.008} position={[0, 0.035, 0.132]}>
            <meshStandardMaterial color="#F2F5FA" roughness={0.7} />
          </RoundedBox>

          {/* arms */}
          <group ref={leftArmRef} position={[-0.215, 0.15, 0]}>
            <mesh position={[0, -0.16, 0]}>
              <capsuleGeometry args={[0.052, 0.26, 4, 10]} />
              <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={accent} />
            </mesh>
            <group ref={leftForeRef} position={[0, -0.31, 0]}>
              <mesh position={[0, -0.09, 0.015]} rotation={[Math.PI / 2, 0, 0]}>
                <capsuleGeometry args={[0.044, 0.16, 4, 10]} />
                <meshStandardMaterial color="#E8EDF4" roughness={0.84} />
              </mesh>
              <mesh position={[0, -0.19, 0.03]}>
                <sphereGeometry args={[0.047, 12, 12]} />
                <meshStandardMaterial color={skin} roughness={0.74} />
              </mesh>
            </group>
          </group>

          <group ref={rightArmRef} position={[0.215, 0.15, 0]}>
            <mesh position={[0, -0.16, 0]}>
              <capsuleGeometry args={[0.052, 0.26, 4, 10]} />
              <meshPhysicalMaterial color={suit} roughness={0.7} sheen={0.35} sheenRoughness={0.8} sheenColor={accent} />
            </mesh>
            <group ref={rightForeRef} position={[0, -0.31, 0]}>
              <mesh position={[0, -0.09, 0.015]} rotation={[Math.PI / 2, 0, 0]}>
                <capsuleGeometry args={[0.044, 0.16, 4, 10]} />
                <meshStandardMaterial color="#E8EDF4" roughness={0.84} />
              </mesh>
              <mesh position={[0, -0.19, 0.03]}>
                <sphereGeometry args={[0.047, 12, 12]} />
                <meshStandardMaterial color={skin} roughness={0.74} />
              </mesh>
            </group>
          </group>

          {/* carried prop: a tablet or a case folder, held at chest height */}
          {carry && (
            <group position={[0, -0.06, 0.28]} rotation={[-0.35, 0, 0]}>
              {carry === "tablet" ? (
                <>
                  <RoundedBox args={[0.30, 0.018, 0.22]} radius={0.012}>
                    <meshStandardMaterial color="#12161F" metalness={0.4} roughness={0.45} />
                  </RoundedBox>
                  <mesh position={[0, 0.011, 0]} rotation={[-Math.PI / 2, 0, 0]}>
                    <planeGeometry args={[0.27, 0.19]} />
                    <meshBasicMaterial color={accent} transparent opacity={0.32} toneMapped={false} />
                  </mesh>
                </>
              ) : (
                <>
                  <RoundedBox args={[0.27, 0.035, 0.34]} radius={0.006}>
                    <meshStandardMaterial color="#B08A54" roughness={0.85} />
                  </RoundedBox>
                  <mesh position={[0, 0.02, 0.01]} rotation={[-Math.PI / 2, 0, 0]}>
                    <planeGeometry args={[0.24, 0.30]} />
                    <meshStandardMaterial color="#E9E3D3" roughness={0.95} />
                  </mesh>
                  <mesh position={[0, 0.04, 0.02]} rotation={[-Math.PI / 2, 0, 0]}>
                    <planeGeometry args={[0.20, 0.24]} />
                    <meshStandardMaterial color="#F5F1E7" roughness={0.95} />
                  </mesh>
                </>
              )}
            </group>
          )}

          {/* head */}
          <group ref={headRef} position={[0, 0.36, 0]}>
            <mesh position={[0, -0.03, 0]}>
              <cylinderGeometry args={[0.04, 0.048, 0.08, 12]} />
              <meshStandardMaterial color={skin} roughness={0.85} />
            </mesh>
            <mesh position={[0, 0.075, 0]}>
              <sphereGeometry args={[0.103, 24, 24]} />
              <meshStandardMaterial color={skin} roughness={0.72} />
            </mesh>
            <mesh position={[0, 0.104, -0.012]} scale={[1.02, 0.85, 1.02]}>
              <sphereGeometry args={[0.105, 20, 20, 0, Math.PI * 2, 0, Math.PI / 1.85]} />
              <meshStandardMaterial color={hair} roughness={0.78} />
            </mesh>
            {seed % 3 === 0 && (
              <mesh position={[0, 0.085, -0.094]} scale={[0.75, 0.95, 0.75]}>
                <sphereGeometry args={[0.058, 14, 12]} />
                <meshStandardMaterial color={hair} roughness={0.78} />
              </mesh>
            )}
            {[-1, 1].map((s) => (
              <mesh key={`ear-${s}`} position={[s * 0.101, 0.07, 0.004]} scale={[0.42, 1, 0.72]}>
                <sphereGeometry args={[0.033, 10, 10]} />
                <meshStandardMaterial color={skin} roughness={0.72} />
              </mesh>
            ))}
            <group ref={eyesRef} position={[0, 0.078, 0]}>
              {[-0.037, 0.037].map((x) => (
                <group key={`eye-${x}`} position={[x, 0, 0.09]}>
                  <mesh>
                    <sphereGeometry args={[0.014, 12, 12]} />
                    <meshStandardMaterial color="#E9EDF2" roughness={0.32} />
                  </mesh>
                  <mesh position={[0, 0, 0.0072]}>
                    <sphereGeometry args={[0.0072, 10, 10]} />
                    <meshStandardMaterial color="#12161F" roughness={0.18} />
                  </mesh>
                </group>
              ))}
            </group>
            {[-0.037, 0.037].map((x) => (
              <mesh key={`brow-${x}`} position={[x, 0.096, 0.095]} rotation={[0.05, 0, x < 0 ? 0.08 : -0.08]}>
                <boxGeometry args={[0.036, 0.008, 0.008]} />
                <meshStandardMaterial color={hair} roughness={0.8} />
              </mesh>
            ))}
            <mesh position={[0, 0.061, 0.099]} scale={[1, 1.25, 1]}>
              <sphereGeometry args={[0.015, 12, 10]} />
              <meshStandardMaterial color={skin} roughness={0.7} />
            </mesh>
            <mesh position={[0, 0.036, 0.097]}>
              <boxGeometry args={[0.032, 0.006, 0.006]} />
              <meshStandardMaterial color="#7A4A3A" roughness={0.82} />
            </mesh>
          </group>
        </group>
      </group>
    </group>
  );
}

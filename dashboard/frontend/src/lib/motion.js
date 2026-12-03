import { useEffect, useState } from "react";

/**
 * Shared motion primitives.
 *
 * The animation in this scene is driven by useFrame, where the delta between
 * frames is not constant. A plain `lerp(a, b, k * dt)` changes behaviour with
 * frame rate: fast on a 30 Hz machine, slow on a 144 Hz one. Everything here
 * uses exponential smoothing, which is frame-rate independent by construction.
 */

/**
 * Frame-rate independent exponential approach.
 *
 * @param current value now
 * @param target  value to approach
 * @param lambda  rate; larger converges faster. ~6 settles in about 300 ms,
 *                ~3 in about 600 ms. Matches the 150-300 ms band for routine
 *                state change and the 300-500 ms band for posture shifts.
 * @param dt      seconds since last frame
 */
export function damp(current, target, lambda, dt) {
  return current + (target - current) * (1 - Math.exp(-lambda * dt));
}

/** Same idea for angles, taking the shortest way round. */
export function dampAngle(current, target, lambda, dt) {
  let diff = ((target - current + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return current + diff * (1 - Math.exp(-lambda * dt));
}

/**
 * Critically damped spring, for the handful of motions that should overshoot
 * slightly and settle — a head turn, an arm reaching. Kept small on purpose:
 * the motion guidance warns against bounce and elastic as a reflex.
 */
export function springStep(state, target, dt, freq = 6, dampingRatio = 0.9) {
  const { value, velocity } = state;
  const stiffness = freq * freq;
  const damping = 2 * dampingRatio * freq;
  const accel = stiffness * (target - value) - damping * velocity;
  const v = velocity + accel * dt;
  return { value: value + v * dt, velocity: v };
}

/**
 * A typing burst envelope: typing comes in runs with pauses between them,
 * rather than a constant oscillation. Deterministic per seed so each analyst
 * keeps their own rhythm across re-renders.
 */
export function typingEnvelope(t, seed = 0, active = true) {
  if (!active) return 0;
  const period = 4.6;
  const phase = ((t * 0.9 + seed * 1.37) % period) / period;
  // Type for ~65% of the cycle, pause for the rest.
  if (phase < 0.30) return 1;
  if (phase < 0.38) return 1 - (phase - 0.30) / 0.08; // decelerate out
  if (phase < 0.70) return 0;
  return (phase - 0.70) / 0.30; // ease back in
}

/** Pseudo-random but stable per (seed, index) pair. */
export function hashNoise(seed, index) {
  const x = Math.sin(seed * 127.1 + index * 311.7) * 43758.5453;
  return x - Math.floor(x);
}

/**
 * A blink envelope: 0 most of the time, a short 1.0 pulse every few seconds.
 * Different periods per seed keep eight analysts from blinking in unison.
 */
export function blinkEnvelope(t, seed = 0) {
  const period = 4.2 + (seed % 5) * 0.63;
  const phase = (t + seed * 1.73) % period;
  if (phase > 0.16) return 0;
  return Math.sin((phase / 0.16) * Math.PI);
}

/**
 * A seated stretch envelope: a three-second ease-in/out every ~26 seconds.
 * Returns 0 outside the stretch so it can bias an existing pose without
 * replacing it, and never fires while a task is running.
 */
export function stretchEnvelope(t, seed = 0) {
  const period = 24 + (seed % 4) * 2.5;
  const phase = (t + seed * 3.1) % period;
  const start = period - 3.4;
  if (phase < start) return 0;
  const p = (phase - start) / 3.4;
  return Math.sin(p * Math.PI);
}

/** `prefers-reduced-motion`, live. */
export function useReducedMotion() {
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return undefined;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setReduced(mq.matches);
    apply();
    if (mq.addEventListener) mq.addEventListener("change", apply);
    else mq.addListener(apply);
    return () => {
      if (mq.removeEventListener) mq.removeEventListener("change", apply);
      else mq.removeListener(apply);
    };
  }, []);

  return reduced;
}

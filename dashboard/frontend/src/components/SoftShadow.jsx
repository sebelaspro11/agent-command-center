import { useMemo } from "react";
import * as THREE from "three";

/**
 * One shared radial-gradient texture for every contact shadow on the floor.
 *
 * A hard black circle under a figure reads as a decal. A soft falloff reads as
 * ambient occlusion, costs one textured quad, and needs no shadow-map pass —
 * the same trade the three.js lighting guidance recommends for grounded props.
 */
let sharedTexture = null;

function shadowTexture() {
  if (sharedTexture) return sharedTexture;

  const size = 128;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  const gradient = ctx.createRadialGradient(
    size / 2,
    size / 2,
    0,
    size / 2,
    size / 2,
    size / 2
  );
  gradient.addColorStop(0, "rgba(0, 0, 0, 0.72)");
  gradient.addColorStop(0.42, "rgba(0, 0, 0, 0.34)");
  gradient.addColorStop(0.72, "rgba(0, 0, 0, 0.1)");
  gradient.addColorStop(1, "rgba(0, 0, 0, 0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  sharedTexture = tex;
  return tex;
}

export default function SoftShadow({
  position = [0, 0.018, 0],
  scale = 0.9,
  opacity = 0.85,
}) {
  const map = useMemo(() => shadowTexture(), []);
  return (
    <mesh position={position} rotation={[-Math.PI / 2, 0, 0]} scale={scale} renderOrder={1}>
      <planeGeometry args={[1, 1]} />
      <meshBasicMaterial
        map={map}
        color="#000000"
        transparent
        opacity={opacity}
        depthWrite={false}
        toneMapped={false}
      />
    </mesh>
  );
}

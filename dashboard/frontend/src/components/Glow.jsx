import { useMemo } from "react";
import * as THREE from "three";

/**
 * A shared soft radial glow, used for monitor spill on the desk.
 *
 * The monitor's own point light was removed: sixteen point lights for sixteen
 * screens forced every lit material through a heavier light loop. A tinted
 * additive quad gives the same pool of light for one transparent draw.
 */
let sharedTexture = null;

function glowTexture() {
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
  gradient.addColorStop(0, "rgba(255, 255, 255, 0.85)");
  gradient.addColorStop(0.4, "rgba(255, 255, 255, 0.34)");
  gradient.addColorStop(0.75, "rgba(255, 255, 255, 0.08)");
  gradient.addColorStop(1, "rgba(255, 255, 255, 0)");
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, size, size);

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  sharedTexture = tex;
  return tex;
}

export default function Glow({
  position = [0, 0, 0],
  rotation = [-Math.PI / 2, 0, 0],
  scale = 1,
  color = "#65A9FF",
  opacity = 0.12,
}) {
  const map = useMemo(() => glowTexture(), []);
  return (
    <mesh position={position} rotation={rotation} scale={scale} renderOrder={2}>
      <planeGeometry args={[1, 1]} />
      <meshBasicMaterial
        map={map}
        color={color}
        transparent
        opacity={opacity}
        depthWrite={false}
        blending={THREE.AdditiveBlending}
        toneMapped={false}
      />
    </mesh>
  );
}

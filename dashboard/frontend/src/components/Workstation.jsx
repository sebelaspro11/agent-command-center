import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import { paintScreen, SCREEN_W, SCREEN_H } from "../lib/screen";
import Glow from "./Glow";
import SoftShadow from "./SoftShadow";

const STATUS_COLORS = {
  IDLE: "#7C8AA5",
  WORKING: "#22C55E",
  THINKING: "#F59E0B",
};

/**
 * A monitor whose screen is a live canvas texture.
 *
 * The canvas is repainted only when the screen spec changes — comparing the
 * serialised spec, not running the painter every frame. A workstation that
 * redrew eight canvases at 60 Hz would cost more than the 3D scene around it.
 */
function Monitor({ position, rotation = [0, 0, 0], accent, working, screen, scale = 1 }) {
  const glowRef = useRef();

  // The spec is plain data, so its serialisation is a stable change signal.
  // Repainting is keyed on that string, not on the object identity, because the
  // parent rebuilds the spec on every render of the floor.
  const signature = JSON.stringify({ accent, screen });

  const texture = useMemo(() => {
    const canvas = document.createElement("canvas");
    canvas.width = SCREEN_W;
    canvas.height = SCREEN_H;
    paintScreen(canvas.getContext("2d"), { color: accent, ...(screen || {}) });

    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace; // canvas colors are sRGB
    tex.anisotropy = 4;
    tex.generateMipmaps = false; // screen content is magnified, not tiled
    tex.minFilter = THREE.LinearFilter;
    return tex;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature]);

  // Cleanup receives the previous texture when the signature changes, and the
  // last one on unmount, so the GPU upload is freed rather than orphaned.
  useEffect(() => () => texture.dispose(), [texture]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (glowRef.current) {
      glowRef.current.material.emissiveIntensity =
        (working ? 0.85 : 0.45) + Math.sin(t * 2.4) * 0.06;
    }
  });

  return (
    <group position={position} rotation={rotation} scale={scale}>
      {/* stand */}
      <mesh position={[0, -0.20, -0.02]}>
        <cylinderGeometry args={[0.018, 0.022, 0.13, 8]} />
        <meshStandardMaterial color="#3A4356" metalness={0.7} roughness={0.35} />
      </mesh>
      <mesh position={[0, -0.265, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[0.09, 0.09, 0.012, 16]} />
        <meshStandardMaterial color="#3A4356" metalness={0.7} roughness={0.35} />
      </mesh>

      {/* bezel */}
      <RoundedBox args={[0.56, 0.35, 0.022]} radius={0.012} position={[0, 0, 0]}>
        <meshStandardMaterial color="#0B0F18" metalness={0.5} roughness={0.4} />
      </RoundedBox>

      {/* backlight glow behind the panel */}
      <mesh ref={glowRef} position={[0, 0, 0.012]}>
        <planeGeometry args={[0.525, 0.318]} />
        <meshStandardMaterial color="#04101C" emissive={accent} emissiveIntensity={0.6} />
      </mesh>

      {/* live content */}
      <mesh position={[0, 0, 0.0165]}>
        <planeGeometry args={[0.512, 0.310]} />
        <meshBasicMaterial map={texture} toneMapped={false} transparent />
      </mesh>

      {/* status pip in the lower bezel */}
      <mesh position={[0, -0.164, 0.013]}>
        <boxGeometry args={[0.09, 0.006, 0.004]} />
        <meshStandardMaterial
          color={accent}
          emissive={accent}
          emissiveIntensity={working ? 1.2 : 0.4}
        />
      </mesh>
    </group>
  );
}

/** Desk dressing that differs by desk, so a role reads before its label does. */
function RoleProps({ profile, topY, deskW, color }) {
  const kit = (profile && profile.kit) || {};
  const tag = profile && profile.tag;

  return (
    <>
      {/* Reporting: a document tablet laid flat beside the keyboard */}
      {kit.tablet && (
        <group position={[deskW / 2 - 0.34, topY + 0.035, 0.10]} rotation={[0, -0.12, 0]}>
          <RoundedBox args={[0.24, 0.012, 0.17]} radius={0.008}>
            <meshStandardMaterial color="#12161F" metalness={0.4} roughness={0.5} />
          </RoundedBox>
          <mesh position={[0, 0.008, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[0.21, 0.145]} />
            <meshBasicMaterial color={color} transparent opacity={0.22} />
          </mesh>
        </group>
      )}

      {/* Collection: a clipboard of open-source tabs */}
      {tag === "COLLECT" && (
        <group position={[-0.62, topY + 0.045, 0.13]} rotation={[0, 0.22, 0]}>
          <RoundedBox args={[0.20, 0.014, 0.26]} radius={0.004}>
            <meshStandardMaterial color="#2A2418" roughness={0.9} />
          </RoundedBox>
          <mesh position={[0, 0.009, 0]} rotation={[-Math.PI / 2, 0, 0]}>
            <planeGeometry args={[0.17, 0.22]} />
            <meshStandardMaterial color="#E9EDF3" roughness={0.95} />
          </mesh>
        </group>
      )}

      {/* Dark web: privacy side panels on the monitors */}
      {tag === "DARKWEB" &&
        [-1, 1].map((s) => (
          <mesh key={`privacy-${s}`} position={[s * 0.46, topY + 0.31, -0.15]} rotation={[0, s * 0.5, 0]}>
            <planeGeometry args={[0.10, 0.36]} />
            <meshStandardMaterial color="#141022" roughness={0.95} side={THREE.DoubleSide} />
          </mesh>
        ))}

      {/* Verification: a second reference sheet on the desk */}
      {tag === "VERIFY" && (
        <mesh position={[deskW / 2 - 0.30, topY + 0.037, 0.12]} rotation={[-Math.PI / 2, 0, 0.35]}>
          <planeGeometry args={[0.19, 0.25]} />
          <meshStandardMaterial color="#DDE7EA" roughness={0.9} side={THREE.DoubleSide} />
        </mesh>
      )}

      {/* Links: a small node diagram pinned under the lamp */}
      {tag === "LINKS" && (
        <group position={[-0.62, topY + 0.04, 0.12]} rotation={[-Math.PI / 2, 0, 0.1]}>
          <planeGeometry args={[0.24, 0.18]} />
          <meshStandardMaterial color="#2A1F2A" roughness={0.9} />
        </group>
      )}
    </>
  );
}

export default function Workstation({
  color = "#65A9FF",
  status = "IDLE",
  hovered = false,
  selected = false,
  layout = "standard", // "standard" | "command"
  profile = null,
  screens = [],
}) {
  const statusColor = STATUS_COLORS[status] || STATUS_COLORS.IDLE;
  const working = status === "WORKING";
  const isCommand = layout === "command";

  const deskW = isCommand ? 2.3 : 1.85;
  const deskD = isCommand ? 0.95 : 0.82;
  const topY = 0.74;
  const ledRef = useRef();
  const haloRef = useRef();

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    if (ledRef.current) {
      ledRef.current.emissiveIntensity =
        status === "IDLE" ? 0.5 : 1.4 + Math.sin(t * 4) * 0.4;
    }
    // "Agent working" pulse: a ring that expands and fades from the desk, so an
    // active analyst is legible across the floor without reading a label.
    if (haloRef.current && status !== "IDLE") {
      const cycle = (t * 0.5) % 1;
      haloRef.current.scale.setScalar(1 + cycle * 0.3);
      haloRef.current.material.opacity = 0.34 * (1 - cycle);
    }
  });

  return (
    <group>
      {/* ---------- FLOOR GLOW / SELECTION ---------- */}
      <Glow
        position={[0, 0.012, 0.2]}
        scale={isCommand ? 3.0 : 2.1}
        color={status === "IDLE" ? "#1E2C44" : statusColor}
        opacity={hovered ? 0.16 : selected ? 0.13 : 0.06}
      />
      <SoftShadow position={[0, 0.011, 0.12]} scale={isCommand ? 2.7 : 1.9} opacity={0.45} />

      {/* Active-agent pulse ring */}
      {status !== "IDLE" && (
        <mesh ref={haloRef} position={[0, 0.014, 0.2]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[isCommand ? 1.02 : 0.92, isCommand ? 1.1 : 1.0, 48]} />
          <meshBasicMaterial color={statusColor} transparent opacity={0.34} depthWrite={false} />
        </mesh>
      )}

      {selected && (
        <mesh position={[0, 0.016, 0.2]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[isCommand ? 1.42 : 0.98, isCommand ? 1.5 : 1.06, 48]} />
          <meshBasicMaterial color={statusColor} transparent opacity={0.85} />
        </mesh>
      )}

      {/* ---------- DESK ---------- */}
      <RoundedBox args={[deskW, 0.05, deskD]} radius={0.015} position={[0, topY, 0]}>
        <meshPhysicalMaterial
          color="#1A2130"
          metalness={0.34}
          roughness={0.34}
          clearcoat={0.42}
          clearcoatRoughness={0.38}
        />
      </RoundedBox>
      {/* desk edge trim */}
      <mesh position={[0, topY - 0.028, deskD / 2 - 0.01]}>
        <boxGeometry args={[deskW - 0.02, 0.012, 0.012]} />
        <meshStandardMaterial color="#2A3242" metalness={0.6} roughness={0.35} />
      </mesh>

      {/* LED strip under the front edge */}
      <mesh ref={ledRef} position={[0, topY - 0.045, deskD / 2]}>
        <boxGeometry args={[deskW - 0.12, 0.008, 0.008]} />
        <meshStandardMaterial color={statusColor} emissive={statusColor} emissiveIntensity={0.5} />
      </mesh>

      {/* legs */}
      {[-1, 1].map((sx) =>
        [-1, 1].map((sz) => (
          <mesh
            key={`leg-${sx}-${sz}`}
            position={[sx * (deskW / 2 - 0.09), (topY - 0.05) / 2, sz * (deskD / 2 - 0.08)]}
          >
            <boxGeometry args={[0.045, topY - 0.05, 0.045]} />
            <meshStandardMaterial color="#3A4356" metalness={0.65} roughness={0.35} />
          </mesh>
        ))
      )}

      {/* modesty panel */}
      <mesh position={[0, topY / 2 - 0.05, -deskD / 2 + 0.06]}>
        <boxGeometry args={[deskW - 0.22, 0.36, 0.02]} />
        <meshStandardMaterial color="#151B28" roughness={0.7} />
      </mesh>

      {/* cable tray and a small form-factor PC, so the desk reads as wired */}
      <mesh position={[0, topY - 0.075, -deskD / 2 + 0.16]}>
        <boxGeometry args={[deskW - 0.28, 0.035, 0.09]} />
        <meshStandardMaterial color="#0D121C" roughness={0.82} metalness={0.2} />
      </mesh>
      <group position={[deskW / 2 - 0.24, 0.24, -deskD / 2 + 0.20]}>
        <RoundedBox args={[0.20, 0.34, 0.34]} radius={0.02}>
          <meshStandardMaterial color="#11161F" metalness={0.5} roughness={0.45} />
        </RoundedBox>
        <mesh position={[0, 0.06, 0.172]}>
          <planeGeometry args={[0.05, 0.012]} />
          <meshStandardMaterial color={color} emissive={color} emissiveIntensity={working ? 1.4 : 0.5} />
        </mesh>
      </group>

      {/* screen spill on the desk surface, replacing sixteen point lights */}
      <Glow
        position={[0, topY + 0.052, 0.10]}
        scale={isCommand ? 1.55 : 1.05}
        color={color}
        opacity={working ? 0.1 : 0.05}
      />

      {/* ---------- MONITORS ---------- */}
      {isCommand ? (
        <>
          <Monitor position={[-0.76, topY + 0.30, -0.16]} rotation={[0, 0.16, 0]} accent={color} working={working} screen={screens[0]} scale={1.3} />
          <Monitor position={[0, topY + 0.34, -0.18]} accent={color} working={working} screen={screens[1]} scale={1.3} />
          <Monitor position={[0.76, topY + 0.30, -0.16]} rotation={[0, -0.16, 0]} accent={color} working={working} screen={screens[2]} scale={1.3} />
        </>
      ) : (
        <>
          <Monitor position={[-0.30, topY + 0.30, -0.16]} rotation={[0, 0.14, 0]} accent={color} working={working} screen={screens[0]} />
          <Monitor position={[0.30, topY + 0.30, -0.16]} rotation={[0, -0.14, 0]} accent={color} working={working} screen={screens[1]} />
        </>
      )}

      {/* ---------- DESK PROPS ---------- */}
      <RoundedBox args={[0.42, 0.018, 0.14]} radius={0.006} position={[0, topY + 0.034, 0.16]}>
        <meshStandardMaterial color="#0F141E" roughness={0.6} />
      </RoundedBox>
      {[-0.035, 0.0, 0.035].map((z, i) => (
        <mesh key={`keys-${i}`} position={[0, topY + 0.045, 0.16 + z]}>
          <boxGeometry args={[0.38, 0.004, 0.018]} />
          <meshStandardMaterial color="#2C3444" roughness={0.8} />
        </mesh>
      ))}
      <mesh position={[0.33, topY + 0.042, 0.16]}>
        <sphereGeometry args={[0.045, 12, 10, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color="#1A2130" roughness={0.5} />
      </mesh>

      <RoundedBox
        args={[0.20, 0.014, 0.26]}
        radius={0.004}
        position={[-0.62, topY + 0.032, 0.10]}
        rotation={[0, 0.18, 0]}
      >
        <meshStandardMaterial color="#E9EDF3" roughness={0.9} />
      </RoundedBox>
      <mesh position={[-0.60, topY + 0.042, 0.10]} rotation={[0, 0.55, 0]}>
        <cylinderGeometry args={[0.006, 0.006, 0.16, 8]} />
        <meshStandardMaterial color={color} roughness={0.5} />
      </mesh>

      <mesh position={[deskW / 2 - 0.18, topY + 0.055, 0.08]}>
        <cylinderGeometry args={[0.045, 0.038, 0.09, 14]} />
        <meshStandardMaterial color="#E9EDF3" roughness={0.55} />
      </mesh>
      <mesh position={[deskW / 2 - 0.13, topY + 0.058, 0.08]}>
        <torusGeometry args={[0.028, 0.007, 8, 12, Math.PI]} />
        <meshStandardMaterial color="#E9EDF3" roughness={0.55} />
      </mesh>

      {/* Desk dressing that differs by role */}
      <RoleProps profile={profile} topY={topY} deskW={deskW} color={color} />

      {/* desk lamp */}
      <group position={[-deskW / 2 + 0.14, topY, -0.18]}>
        <mesh position={[0, 0.01, 0]}>
          <cylinderGeometry args={[0.055, 0.055, 0.02, 12]} />
          <meshStandardMaterial color="#2C3444" metalness={0.6} roughness={0.4} />
        </mesh>
        <mesh position={[0.03, 0.18, 0.02]} rotation={[0, 0, -0.35]}>
          <cylinderGeometry args={[0.008, 0.008, 0.34, 8]} />
          <meshStandardMaterial color="#2C3444" metalness={0.6} roughness={0.4} />
        </mesh>
        <mesh position={[0.09, 0.34, 0.05]} rotation={[0.5, 0, -0.3]}>
          <coneGeometry args={[0.055, 0.07, 12, 1, true]} />
          <meshStandardMaterial color="#39435A" side={THREE.DoubleSide} metalness={0.4} roughness={0.5} />
        </mesh>
        <pointLight position={[0.10, 0.32, 0.08]} color="#FFE9C4" intensity={0.35} distance={1.1} />
      </group>

      {/* ---------- CHAIR ---------- */}
      <group position={[0, 0, 0.44]}>
        <RoundedBox args={[0.46, 0.07, 0.44]} radius={0.03} position={[0, 0.45, 0]}>
          <meshPhysicalMaterial color="#242C3C" roughness={0.76} sheen={0.35} sheenRoughness={0.9} sheenColor="#7C8DB0" />
        </RoundedBox>
        <RoundedBox args={[0.44, 0.52, 0.07]} radius={0.03} position={[0, 0.74, 0.21]} rotation={[0.12, 0, 0]}>
          <meshPhysicalMaterial color="#242C3C" roughness={0.76} sheen={0.35} sheenRoughness={0.9} sheenColor="#7C8DB0" />
        </RoundedBox>
        <RoundedBox args={[0.24, 0.13, 0.06]} radius={0.025} position={[0, 1.05, 0.245]} rotation={[0.12, 0, 0]}>
          <meshPhysicalMaterial color="#2A3346" roughness={0.74} sheen={0.3} sheenRoughness={0.9} sheenColor="#7C8DB0" />
        </RoundedBox>
        <mesh position={[0, 0.30, 0]}>
          <cylinderGeometry args={[0.028, 0.028, 0.30, 10]} />
          <meshStandardMaterial color="#8A94A8" metalness={0.75} roughness={0.3} />
        </mesh>
        {[0, 1, 2, 3, 4].map((i) => {
          const a = (i / 5) * Math.PI * 2;
          return (
            <mesh
              key={`spoke-${i}`}
              position={[Math.cos(a) * 0.15, 0.12, Math.sin(a) * 0.15]}
              rotation={[0, -a, Math.PI / 2]}
            >
              <boxGeometry args={[0.03, 0.30, 0.02]} />
              <meshStandardMaterial color="#8A94A8" metalness={0.75} roughness={0.3} />
            </mesh>
          );
        })}
        {[-1, 1].map((s) => (
          <group key={`arm-${s}`}>
            <mesh position={[s * 0.26, 0.56, 0.02]}>
              <boxGeometry args={[0.05, 0.03, 0.26]} />
              <meshStandardMaterial color="#2A3346" roughness={0.7} />
            </mesh>
            <mesh position={[s * 0.26, 0.42, 0.02]}>
              <boxGeometry args={[0.03, 0.24, 0.03]} />
              <meshStandardMaterial color="#8A94A8" metalness={0.7} roughness={0.35} />
            </mesh>
          </group>
        ))}
      </group>
    </group>
  );
}

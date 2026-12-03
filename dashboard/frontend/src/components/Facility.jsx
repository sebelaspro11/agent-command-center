import { useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { RoundedBox } from "@react-three/drei";
import * as THREE from "three";

import Glow from "./Glow";
import SoftShadow from "./SoftShadow";

/** Deterministic value noise, so the carpet looks the same on every reload. */
function makeNoise(seed) {
  let state = seed;
  return () => {
    state = (state * 16807) % 2147483647;
    return state / 2147483647;
  };
}

/**
 * Carpet-tile floor. A mirrored, perfectly flat plane under an office reads as
 * a showroom; a matte tiled carpet with slight per-tile variation reads as a
 * room that people work in. The map is generated once and repeated.
 */
function CarpetFloor() {
  const texture = useMemo(() => {
    const size = 512;
    const tile = size / 4;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    const noise = makeNoise(731);

    for (let row = 0; row < 4; row += 1) {
      for (let col = 0; col < 4; col += 1) {
        const level = 20 + Math.floor(noise() * 8);
        ctx.fillStyle = `rgb(${level}, ${level + 6}, ${level + 16})`;
        ctx.fillRect(col * tile, row * tile, tile, tile);
      }
    }

    // Sparse fibre speckle: enough to break up the flat fill, not enough to
    // read as noise when the camera is close.
    for (let i = 0; i < 1400; i += 1) {
      const x = noise() * size;
      const y = noise() * size;
      const a = 0.018 + noise() * 0.03;
      ctx.fillStyle = `rgba(150, 172, 205, ${a})`;
      ctx.fillRect(x, y, 1.4, 1.4);
    }

    // Tile seams.
    ctx.strokeStyle = "rgba(4, 8, 16, 0.55)";
    ctx.lineWidth = 2;
    for (let i = 0; i <= 4; i += 1) {
      ctx.beginPath();
      ctx.moveTo(i * tile, 0);
      ctx.lineTo(i * tile, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, i * tile);
      ctx.lineTo(size, i * tile);
      ctx.stroke();
    }

    const tex = new THREE.CanvasTexture(canvas);
    tex.wrapS = THREE.RepeatWrapping;
    tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(11, 10);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    tex.needsUpdate = true;
    return tex;
  }, []);

  return (
    <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
      <planeGeometry args={[26.4, 24.4]} />
      <meshStandardMaterial map={texture} roughness={0.88} metalness={0.04} />
    </mesh>
  );
}

/** Large video wall at the back of the operations floor. */
function VideoWall({ position = [0, 0, 0] }) {
  const panelsRef = useRef([]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    for (let i = 0; i < panelsRef.current.length; i += 1) {
      const p = panelsRef.current[i];
      if (!p) continue;
      p.material.emissiveIntensity =
        0.55 + Math.sin(t * (0.7 + (i % 5) * 0.13) + i) * 0.18;
    }
  });

  const panels = [];
  for (let row = 0; row < 3; row += 1) {
    for (let col = 0; col < 8; col += 1) {
      panels.push({ row, col });
    }
  }

  const panelW = 1.42;
  const panelH = 0.95;
  const gap = 0.06;

  return (
    <group position={position}>
      {/* frame */}
      <RoundedBox
        args={[8 * (panelW + gap) + 0.3, 3 * (panelH + gap) + 0.3, 0.18]}
        radius={0.05}
        position={[0, 0, -0.12]}
      >
        <meshStandardMaterial color="#0A0E17" metalness={0.5} roughness={0.5} />
      </RoundedBox>

      {panels.map(({ row, col }, i) => {
        const x = (col - 3.5) * (panelW + gap);
        const y = (1 - row) * (panelH + gap);
        return (
          <mesh
            key={i}
            ref={(el) => {
              panelsRef.current[i] = el;
            }}
            position={[x, y, 0.01]}
          >
            <planeGeometry args={[panelW, panelH]} />
            <meshStandardMaterial
              color="#07131F"
              emissive={row === 1 && col % 3 === 0 ? "#42D6C5" : "#2E6390"}
              emissiveIntensity={row === 1 && col % 3 === 0 ? 0.75 : 0.42}
            />
          </mesh>
        );
      })}

      {/* data bars over the wall */}
      {Array.from({ length: 26 }).map((_, i) => (
        <mesh
          key={`bar-${i}`}
          position={[-5.6 + i * 0.45, -1.05 + ((i * 7) % 5) * 0.06, 0.03]}
        >
          <planeGeometry args={[0.16, 0.03 + ((i * 5) % 7) * 0.02]} />
          <meshBasicMaterial
            color={i % 4 === 0 ? "#42D6C5" : "#5E8FBE"}
            transparent
            opacity={0.28}
          />
        </mesh>
      ))}

      {/* speaker / camera bar under the wall */}
      <mesh position={[0, -1.78, 0.06]}>
        <boxGeometry args={[5.4, 0.09, 0.08]} />
        <meshStandardMaterial color="#0B1019" metalness={0.6} roughness={0.4} />
      </mesh>
      {[-2.1, 2.1].map((x) => (
        <mesh key={`speaker-${x}`} position={[x, -1.78, 0.11]}>
          <circleGeometry args={[0.065, 20]} />
          <meshStandardMaterial color="#151D2A" metalness={0.5} roughness={0.6} />
        </mesh>
      ))}

      <pointLight position={[0, 0, 1.6]} color="#4E8FC7" intensity={22} distance={16} decay={2} />
    </group>
  );
}

/** The raised command platform at the back of the floor. */
function CommandDais() {
  const posts = [
    [-2.18, 0],
    [-1.54, -1.54],
    [0, -2.18],
    [1.54, -1.54],
    [2.18, 0],
  ];

  return (
    <group position={[0, 0, -8.6]}>
      <mesh position={[0, 0.08, 0]} receiveShadow>
        <cylinderGeometry args={[2.24, 2.34, 0.16, 64]} />
        <meshStandardMaterial color="#1A2232" metalness={0.24} roughness={0.52} />
      </mesh>
      <mesh position={[0, 0.163, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <ringGeometry args={[2.22, 2.33, 64]} />
        <meshBasicMaterial color="#A68BFF" transparent opacity={0.5} toneMapped={false} />
      </mesh>

      {/* two shallow steps at the front */}
      <mesh position={[0, 0.065, 2.42]}>
        <boxGeometry args={[1.8, 0.13, 0.52]} />
        <meshStandardMaterial color="#1A2232" metalness={0.24} roughness={0.52} />
      </mesh>
      <mesh position={[0, 0.032, 2.92]}>
        <boxGeometry args={[2.0, 0.064, 0.5]} />
        <meshStandardMaterial color="#161E2C" metalness={0.2} roughness={0.58} />
      </mesh>
      {[2.42, 2.92].map((z, i) => (
        <mesh key={`step-led-${z}`} position={[0, 0.134 - i * 0.064, z + 0.25]}>
          <boxGeometry args={[1.5 - i * 0.15, 0.006, 0.014]} />
          <meshBasicMaterial color="#A68BFF" transparent opacity={0.55} toneMapped={false} />
        </mesh>
      ))}

      {/* low glass balustrade around the rear half */}
      <mesh position={[0, 0.62, 0]}>
        <cylinderGeometry args={[2.2, 2.2, 0.9, 48, 1, true, Math.PI / 2, Math.PI]} />
        <meshStandardMaterial
          color="#7FA8D8"
          transparent
          opacity={0.07}
          metalness={0.6}
          roughness={0.1}
          side={THREE.DoubleSide}
          depthWrite={false}
        />
      </mesh>
      <mesh position={[0, 1.1, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <torusGeometry args={[2.2, 0.018, 8, 48, Math.PI]} />
        <meshStandardMaterial color="#3A4A62" metalness={0.75} roughness={0.3} />
      </mesh>
      {posts.map(([x, z]) => (
        <mesh key={`post-${x}-${z}`} position={[x, 0.62, z]}>
          <cylinderGeometry args={[0.018, 0.018, 0.9, 8]} />
          <meshStandardMaterial color="#3A4A62" metalness={0.75} roughness={0.3} />
        </mesh>
      ))}
      <Glow position={[0, 0.17, 0.6]} scale={4.2} color="#A68BFF" opacity={0.07} />
    </group>
  );
}

/** A tall window band on the right wall; it gives the room an outside and a cool wash. */
function WindowWall() {
  return (
    <group position={[12.97, 3.0, 1.6]} rotation={[0, -Math.PI / 2, 0]}>
      <mesh>
        <planeGeometry args={[6.2, 2.5]} />
        <meshStandardMaterial
          color="#0C1725"
          emissive="#1B3A5A"
          emissiveIntensity={0.55}
          metalness={0.55}
          roughness={0.22}
        />
      </mesh>
      {[-2.7, -1.35, 0, 1.35, 2.7].map((x) => (
        <mesh key={`win-mullion-${x}`} position={[x, 0, 0.012]}>
          <boxGeometry args={[0.045, 2.5, 0.035]} />
          <meshStandardMaterial color="#243044" metalness={0.8} roughness={0.3} />
        </mesh>
      ))}
      <mesh position={[0, -1.22, 0.012]}>
        <boxGeometry args={[6.2, 0.06, 0.04]} />
        <meshStandardMaterial color="#243044" metalness={0.8} roughness={0.3} />
      </mesh>
      <mesh position={[0, 1.22, 0.012]}>
        <boxGeometry args={[6.2, 0.06, 0.04]} />
        <meshStandardMaterial color="#243044" metalness={0.8} roughness={0.3} />
      </mesh>
      <pointLight position={[0, 0, 1.4]} color="#4E8FC7" intensity={14} distance={8} decay={2} />
    </group>
  );
}

/** A glass-walled briefing room, so the floor has a second kind of room on it. */
function BriefingRoom({ position = [9.5, 0, 6.8] }) {
  const w = 3.4;
  const d = 3.0;
  const h = 2.5;

  const glass = (
    <meshStandardMaterial
      color="#7FA8D8"
      transparent
      opacity={0.055}
      metalness={0.65}
      roughness={0.08}
      side={THREE.DoubleSide}
      depthWrite={false}
    />
  );

  const frameMat = <meshStandardMaterial color="#2A3548" metalness={0.75} roughness={0.3} />;

  return (
    <group position={position}>
      {/* floor finish */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.012, 0]}>
        <planeGeometry args={[w - 0.28, d - 0.28]} />
        <meshStandardMaterial color="#1B2332" roughness={0.95} />
      </mesh>

      {/* glass walls: front, back, left; the right side uses the building wall */}
      {[
        { pos: [0, h / 2, d / 2], size: [w, h], rot: [0, 0, 0] },
        { pos: [0, h / 2, -d / 2], size: [w, h], rot: [0, 0, 0] },
        { pos: [-w / 2, h / 2, 0], size: [d, h], rot: [0, Math.PI / 2, 0] },
        { pos: [w / 2, h / 2, 0], size: [d, h], rot: [0, Math.PI / 2, 0] },
      ].map((pane, i) => (
        <mesh key={`glass-${i}`} position={pane.pos} rotation={pane.rot}>
          <planeGeometry args={pane.size} />
          {glass}
        </mesh>
      ))}

      {/* frames and mullions */}
      {[
        [0, h, d / 2, w, 0.06],
        [0, 0.03, d / 2, w, 0.06],
        [-w / 2, h, d / 2, 0.06, 0.06],
        [w / 2, h, d / 2, 0.06, 0.06],
        [-w / 2, 0.03, d / 2, 0.06, 0.06],
        [w / 2, 0.03, d / 2, 0.06, 0.06],
        [-w / 2, h / 2, 0, 0.06, 0.06],
      ].map(([x, y, z, sx, sz], i) => (
        <mesh key={`frame-${i}`} position={[x, y, z]}>
          <boxGeometry args={[sx, 0.06, sz]} />
          {frameMat}
        </mesh>
      ))}
      {[-w / 4, w / 4].map((x) => (
        <mesh key={`mullion-${x}`} position={[x, h / 2, d / 2]}>
          <boxGeometry args={[0.035, h, 0.035]} />
          {frameMat}
        </mesh>
      ))}

      {/* frosted privacy band */}
      <mesh position={[0, 1.35, d / 2 - 0.006]}>
        <planeGeometry args={[w - 0.1, 0.42]} />
        <meshStandardMaterial color="#B8CBE2" transparent opacity={0.12} roughness={0.4} depthWrite={false} />
      </mesh>

      {/* door frame in the left-front corner */}
      <mesh position={[-w / 2 + 0.02, 1.02, d / 2 - 0.55]} rotation={[0, Math.PI / 2, 0]}>
        <boxGeometry args={[0.9, 2.04, 0.035]} />
        <meshStandardMaterial color="#2A3548" metalness={0.7} roughness={0.35} />
      </mesh>

      {/* meeting table */}
      <group position={[0, 0, -0.1]}>
        <RoundedBox args={[1.85, 0.06, 0.95]} radius={0.02} position={[0, 0.74, 0]}>
          <meshPhysicalMaterial color="#161D29" metalness={0.2} roughness={0.32} clearcoat={0.5} clearcoatRoughness={0.3} />
        </RoundedBox>
        <mesh position={[0, 0.36, 0]}>
          <cylinderGeometry args={[0.09, 0.16, 0.7, 12]} />
          <meshStandardMaterial color="#303B4E" metalness={0.6} roughness={0.35} />
        </mesh>
        <mesh position={[0, 0.03, 0]}>
          <cylinderGeometry args={[0.38, 0.42, 0.04, 20]} />
          <meshStandardMaterial color="#202838" metalness={0.5} roughness={0.4} />
        </mesh>
        <mesh position={[0, 0.79, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <planeGeometry args={[0.62, 0.38]} />
          <meshBasicMaterial color="#65A9FF" transparent opacity={0.08} toneMapped={false} />
        </mesh>
      </group>

      {/* four chairs around the table */}
      {[
        [-0.55, 0.72, 0],
        [0.55, 0.72, 0],
        [-0.55, -0.72, 0],
        [0.55, -0.72, 0],
      ].map(([x, z], i) => (
        <group key={`meeting-chair-${i}`} position={[x, 0, z]} rotation={[0, i < 2 ? Math.PI : 0, 0]}>
          <RoundedBox args={[0.42, 0.06, 0.40]} radius={0.03} position={[0, 0.46, 0]}>
            <meshPhysicalMaterial color="#242C3C" roughness={0.78} sheen={0.3} sheenRoughness={0.9} sheenColor="#7C8DB0" />
          </RoundedBox>
          <RoundedBox args={[0.40, 0.44, 0.06]} radius={0.03} position={[0, 0.72, 0.19]} rotation={[0.1, 0, 0]}>
            <meshPhysicalMaterial color="#242C3C" roughness={0.78} sheen={0.3} sheenRoughness={0.9} sheenColor="#7C8DB0" />
          </RoundedBox>
          <mesh position={[0, 0.24, 0]}>
            <cylinderGeometry args={[0.03, 0.03, 0.44, 8]} />
            <meshStandardMaterial color="#8A94A8" metalness={0.7} roughness={0.3} />
          </mesh>
        </group>
      ))}

      {/* wall display on the back glass wall */}
      <mesh position={[0, 1.78, -d / 2 + 0.02]}>
        <planeGeometry args={[1.7, 0.9]} />
        <meshStandardMaterial color="#07131F" emissive="#2E6390" emissiveIntensity={0.55} />
      </mesh>
      <mesh position={[0, 1.78, -d / 2 + 0.03]}>
        <boxGeometry args={[1.8, 1.0, 0.03]} />
        <meshStandardMaterial color="#0A0E17" metalness={0.5} roughness={0.5} />
      </mesh>

      {/* coffee counter along the right wall */}
      <group position={[w / 2 - 0.28, 0, -0.75]}>
        <RoundedBox args={[0.5, 0.9, 1.1]} radius={0.02} position={[0, 0.45, 0]}>
          <meshStandardMaterial color="#202838" roughness={0.7} metalness={0.2} />
        </RoundedBox>
        <RoundedBox args={[0.46, 0.04, 1.02]} radius={0.01} position={[0, 0.92, 0]}>
          <meshPhysicalMaterial color="#303A4C" metalness={0.3} roughness={0.34} clearcoat={0.4} />
        </RoundedBox>
        <RoundedBox args={[0.28, 0.34, 0.28]} radius={0.02} position={[0, 1.11, 0.12]}>
          <meshStandardMaterial color="#11161F" metalness={0.6} roughness={0.35} />
        </RoundedBox>
        <mesh position={[0, 1.11, 0.27]}>
          <planeGeometry args={[0.11, 0.04]} />
          <meshStandardMaterial color="#65A9FF" emissive="#65A9FF" emissiveIntensity={0.7} />
        </mesh>
        {[-0.30, 0.34].map((z) => (
          <mesh key={`cup-${z}`} position={[0.12, 1.0, z]}>
            <cylinderGeometry args={[0.035, 0.03, 0.08, 10]} />
            <meshStandardMaterial color="#E9EDF3" roughness={0.55} />
          </mesh>
        ))}
      </group>

      <pointLight position={[0, 2.2, 0]} color="#FFE9C4" intensity={14} distance={6} decay={2} />
      <pointLight position={[0, 2.15, -0.6]} color="#65A9FF" intensity={7} distance={5} decay={2} />
    </group>
  );
}

/** Suspended ceiling beams with linear fixtures; no ceiling, just the frame. */
function CeilingTruss() {
  const beams = [-8.8, -3.4, 2.0, 7.4];
  return (
    <group>
      {beams.map((z) => (
        <group key={`beam-${z}`} position={[0, 5.75, z]}>
          <mesh>
            <boxGeometry args={[26, 0.12, 0.12]} />
            <meshStandardMaterial color="#1A2333" metalness={0.65} roughness={0.4} />
          </mesh>
          {[-7.2, 0, 7.2].map((x) => (
            <group key={`fixture-${x}`} position={[x, -0.14, 0]}>
              <mesh>
                <boxGeometry args={[1.25, 0.07, 0.18]} />
                <meshStandardMaterial color="#1A2333" metalness={0.6} roughness={0.38} />
              </mesh>
              <mesh position={[0, -0.042, 0]}>
                <boxGeometry args={[1.12, 0.012, 0.12]} />
                <meshStandardMaterial color="#DCE8FF" emissive="#DCE8FF" emissiveIntensity={0.85} />
              </mesh>
            </group>
          ))}
        </group>
      ))}
    </group>
  );
}

function WallClock({ position = [12.96, 3.9, 6.2] }) {
  const lastSecond = useRef(-1);
  const canvas = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 256;
    return c;
  }, []);
  const texture = useMemo(() => {
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  }, [canvas]);

  useFrame(() => {
    const now = new Date();
    const second = now.getUTCSeconds();
    if (second === lastSecond.current) return;
    lastSecond.current = second;

    const ctx = canvas.getContext("2d");
    const S = 256;
    const c = S / 2;
    ctx.clearRect(0, 0, S, S);

    ctx.beginPath();
    ctx.arc(c, c, 118, 0, Math.PI * 2);
    ctx.fillStyle = "#0B1019";
    ctx.fill();
    ctx.lineWidth = 6;
    ctx.strokeStyle = "#2A3548";
    ctx.stroke();

    for (let i = 0; i < 60; i += 1) {
      const a = (i / 60) * Math.PI * 2;
      const major = i % 5 === 0;
      ctx.beginPath();
      ctx.moveTo(c + Math.cos(a) * (major ? 88 : 100), c + Math.sin(a) * (major ? 88 : 100));
      ctx.lineTo(c + Math.cos(a) * 108, c + Math.sin(a) * 108);
      ctx.lineWidth = major ? 4 : 1.5;
      ctx.strokeStyle = major ? "#C9D8F0" : "#5D6B87";
      ctx.stroke();
    }

    const hour = now.getUTCHours() % 12;
    const minute = now.getUTCMinutes();
    const hands = [
      [((hour + minute / 60) / 12) * Math.PI * 2, 52, 7, "#E4ECFA"],
      [((minute + second / 60) / 60) * Math.PI * 2, 78, 5, "#E4ECFA"],
      [(second / 60) * Math.PI * 2, 88, 2.5, "#42D6C5"],
    ];
    for (const [a, len, width, color] of hands) {
      ctx.beginPath();
      ctx.moveTo(c, c);
      ctx.lineTo(c + Math.cos(a - Math.PI / 2) * len, c + Math.sin(a - Math.PI / 2) * len);
      ctx.lineWidth = width;
      ctx.lineCap = "round";
      ctx.strokeStyle = color;
      ctx.stroke();
    }

    ctx.fillStyle = "#8FA3CC";
    ctx.font = "600 15px Inter, Helvetica, Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("UTC", c, c + 40);

    texture.needsUpdate = true;
  });

  return (
    <group position={position} rotation={[0, -Math.PI / 2, 0]}>
      <mesh>
        <circleGeometry args={[0.36, 48]} />
        <meshBasicMaterial map={texture} toneMapped={false} />
      </mesh>
      <mesh position={[0, 0, -0.015]}>
        <torusGeometry args={[0.37, 0.018, 8, 48]} />
        <meshStandardMaterial color="#2A3548" metalness={0.75} roughness={0.3} />
      </mesh>
    </group>
  );
}

/** A small break counter in the open part of the floor, so the room reads as staffed. */
function BreakArea({ position = [3.6, 0, 5.1] }) {
  return (
    <group position={position} rotation={[0, -0.28, 0]}>
      <RoundedBox args={[1.9, 0.88, 0.62]} radius={0.02} position={[0, 0.44, 0]}>
        <meshStandardMaterial color="#1C2433" roughness={0.72} metalness={0.2} />
      </RoundedBox>
      <RoundedBox args={[2.0, 0.04, 0.7]} radius={0.01} position={[0, 0.9, 0]}>
        <meshPhysicalMaterial color="#303A4C" metalness={0.3} roughness={0.34} clearcoat={0.4} />
      </RoundedBox>

      {/* coffee machine */}
      <RoundedBox args={[0.36, 0.44, 0.3]} radius={0.02} position={[-0.5, 1.12, 0]}>
        <meshStandardMaterial color="#11161F" metalness={0.6} roughness={0.35} />
      </RoundedBox>
      <mesh position={[-0.5, 1.12, 0.155]}>
        <planeGeometry args={[0.14, 0.05]} />
        <meshStandardMaterial color="#42D6C5" emissive="#42D6C5" emissiveIntensity={0.7} />
      </mesh>
      {[-0.2, 0.02].map((x) => (
        <mesh key={`break-cup-${x}`} position={[x, 1.0, 0.18]}>
          <cylinderGeometry args={[0.035, 0.03, 0.08, 10]} />
          <meshStandardMaterial color="#E9EDF3" roughness={0.55} />
        </mesh>
      ))}

      {/* water cooler */}
      <mesh position={[0.68, 0.42, 0]}>
        <cylinderGeometry args={[0.16, 0.18, 0.84, 14]} />
        <meshStandardMaterial color="#D5DCE6" roughness={0.6} />
      </mesh>
      <mesh position={[0.68, 1.02, 0]}>
        <cylinderGeometry args={[0.14, 0.16, 0.34, 14]} />
        <meshStandardMaterial color="#7FB6E8" transparent opacity={0.6} roughness={0.2} metalness={0.2} />
      </mesh>

      {/* two stools */}
      {[-0.55, 0.15].map((x) => (
        <group key={`stool-${x}`} position={[x, 0, 0.72]}>
          <mesh position={[0, 0.52, 0]}> 
            <cylinderGeometry args={[0.16, 0.16, 0.06, 14]} />
            <meshStandardMaterial color="#242C3C" roughness={0.7} />
          </mesh>
          <mesh position={[0, 0.26, 0]}>
            <cylinderGeometry args={[0.025, 0.025, 0.48, 8]} />
            <meshStandardMaterial color="#8A94A8" metalness={0.7} roughness={0.3} />
          </mesh>
        </group>
      ))}

      <pointLight position={[0, 1.7, 0.3]} color="#FFE9C4" intensity={5} distance={3.5} decay={2} />
      <SoftShadow position={[0, 0.012, 0.1]} scale={2.6} opacity={0.32} />
    </group>
  );
}

/** A potted plant for the corners of the floor. */
function Plant({ position, scale = 1 }) {
  return (
    <group position={position} scale={scale}>
      <mesh position={[0, 0.22, 0]}>
        <cylinderGeometry args={[0.22, 0.16, 0.44, 14]} />
        <meshStandardMaterial color="#2A3242" roughness={0.75} />
      </mesh>
      <mesh position={[0, 0.445, 0]}>
        <cylinderGeometry args={[0.20, 0.20, 0.02, 14]} />
        <meshStandardMaterial color="#1E2532" roughness={0.9} />
      </mesh>
      <mesh position={[0, 0.455, 0]}>
        <cylinderGeometry args={[0.18, 0.18, 0.015, 14]} />
        <meshStandardMaterial color="#1B1712" roughness={1} />
      </mesh>
      {Array.from({ length: 13 }).map((_, i) => {
        const a = (i / 13) * Math.PI * 2;
        const r = 0.08 + (i % 4) * 0.045;
        const h = 0.64 + (i % 5) * 0.11;
        return (
          <mesh
            key={i}
            position={[Math.cos(a) * r, h, Math.sin(a) * r]}
            rotation={[0.36 * Math.cos(a), a, 0.36 * Math.sin(a)]}
          >
            <coneGeometry args={[0.085, 0.34, 6]} />
            <meshStandardMaterial color={i % 2 ? "#2E6B4F" : "#3B8261"} roughness={0.86} />
          </mesh>
        );
      })}
    </group>
  );
}

/** Server line at the back-left: three racks, status LEDs, cable tray. */
function ServerRacks() {
  const ledRefs = useRef([]);

  useFrame((state) => {
    const t = state.clock.elapsedTime;
    for (let i = 0; i < ledRefs.current.length; i += 1) {
      const led = ledRefs.current[i];
      if (!led) continue;
      const on = Math.sin(t * (2 + (i % 5) * 0.7) + i * 1.3) > -0.25;
      led.material.opacity = on ? 0.9 : 0.18;
    }
  });

  return (
    <group>
      {[-9.7, -8.55, -7.4].map((x, rack) => (
        <group key={`rack-${x}`} position={[x, 0, -9.6]}>
          <RoundedBox args={[1.0, 2.15, 0.92]} radius={0.03} position={[0, 1.08, 0]}>
            <meshStandardMaterial color="#141A26" metalness={0.6} roughness={0.45} />
          </RoundedBox>
          <mesh position={[0, 1.08, 0.47]}>
            <planeGeometry args={[0.9, 2.0]} />
            <meshStandardMaterial color="#0A0F18" metalness={0.4} roughness={0.3} transparent opacity={0.35} />
          </mesh>
          {Array.from({ length: 11 }).map((_, i) => (
            <mesh key={`unit-${i}`} position={[0, 0.34 + i * 0.155, 0.468]}>
              <planeGeometry args={[0.82, 0.028]} />
              <meshBasicMaterial color={i % 4 === 0 ? "#22C55E" : "#3E7CB1"} transparent opacity={0.7} />
            </mesh>
          ))}
          {Array.from({ length: 5 }).map((_, i) => (
            <mesh
              key={`led-${i}`}
              ref={(el) => {
                ledRefs.current[rack * 5 + i] = el;
              }}
              position={[-0.28 + i * 0.14, 2.0, 0.476]}
            >
              <circleGeometry args={[0.014, 8]} />
              <meshBasicMaterial color={i % 2 ? "#22C55E" : "#F59E0B"} transparent opacity={0.9} />
            </mesh>
          ))}
          <mesh position={[0.34, 1.05, 0.5]}>
            <boxGeometry args={[0.03, 0.18, 0.03]} />
            <meshStandardMaterial color="#8A94A8" metalness={0.8} roughness={0.3} />
          </mesh>
        </group>
      ))}

      {/* overhead cable tray */}
      <mesh position={[-8.55, 2.55, -9.6]}>
        <boxGeometry args={[3.8, 0.06, 0.7]} />
        <meshStandardMaterial color="#1A2333" metalness={0.6} roughness={0.4} />
      </mesh>
      {[-10.4, -6.7].map((x) => (
        <mesh key={`tray-post-${x}`} position={[x, 2.3, -9.6]}>
          <cylinderGeometry args={[0.025, 0.025, 0.5, 8]} />
          <meshStandardMaterial color="#3A4356" metalness={0.7} roughness={0.35} />
        </mesh>
      ))}
      <pointLight position={[-8.5, 2.4, -8.6]} color="#3E7CB1" intensity={4} distance={4} decay={2} />
    </group>
  );
}

/** A small printer station balances the server line on the right. */
function PrinterStation() {
  return (
    <group position={[9.0, 0, -9.4]}>
      <RoundedBox args={[1.2, 0.95, 0.85]} radius={0.03} position={[0, 0.48, 0]}>
        <meshStandardMaterial color="#1A2231" metalness={0.3} roughness={0.55} />
      </RoundedBox>
      <mesh position={[0, 0.98, 0]}>
        <boxGeometry args={[1.0, 0.06, 0.7]} />
        <meshStandardMaterial color="#242E40" metalness={0.4} roughness={0.45} />
      </mesh>
      <mesh position={[0, 0.72, 0.43]}>
        <planeGeometry args={[0.5, 0.08]} />
        <meshBasicMaterial color="#0B1019" />
      </mesh>
      <mesh position={[0.42, 0.9, 0.36]}>
        <circleGeometry args={[0.022, 12]} />
        <meshBasicMaterial color="#22C55E" transparent opacity={0.85} />
      </mesh>
      <mesh position={[0, 1.17, -0.1]}>
        <boxGeometry args={[0.50, 0.24, 0.28]} />
        <meshStandardMaterial color="#9AA3B2" roughness={0.86} />
      </mesh>
    </group>
  );
}

export default function Facility() {
  const walls = useMemo(
    () => [
      { pos: [0, 3, -11.2], size: [26, 6, 0.3] },
      { pos: [-13.1, 3, 0], size: [0.3, 6, 24] },
      { pos: [13.1, 3, 0], size: [0.3, 6, 24] },
    ],
    []
  );

  return (
    <group>
      <CarpetFloor />

      {/* Central aisle — a slightly lighter strip, with edge lighting. */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.006, 1.0]}>
        <planeGeometry args={[2.6, 17]} />
        <meshStandardMaterial color="#1C2638" roughness={0.8} metalness={0.08} transparent opacity={0.62} />
      </mesh>
      {[-1.28, 1.28].map((x) => (
        <mesh key={`aisle-edge-${x}`} position={[x, 0.012, 1.0]}>
          <boxGeometry args={[0.035, 0.008, 17]} />
          <meshBasicMaterial color="#3E6FA0" transparent opacity={0.55} toneMapped={false} />
        </mesh>
      ))}

      {/* ---------- WALLS ---------- */}
      {walls.map((w, i) => (
        <mesh key={`wall-${i}`} position={w.pos}>
          <boxGeometry args={w.size} />
          <meshStandardMaterial color="#0B101B" metalness={0.35} roughness={0.7} />
        </mesh>
      ))}

      {/* Glass partitions with frames */}
      {[-13.0, 13.0].map((x) => (
        <group key={`glass-${x}`}>
          <mesh position={[x, 2.4, 0]} rotation={[0, Math.PI / 2, 0]}>
            <planeGeometry args={[22, 4.2]} />
            <meshStandardMaterial
              color="#5E86B8"
              transparent
              opacity={0.08}
              metalness={0.9}
              roughness={0.08}
              side={THREE.DoubleSide}
            />
          </mesh>
          {[-8, -4, 0, 4, 8].map((z) => (
            <mesh key={`mullion-${z}`} position={[x, 2.4, z]}>
              <boxGeometry args={[0.06, 4.2, 0.06]} />
              <meshStandardMaterial color="#243044" metalness={0.8} roughness={0.3} />
            </mesh>
          ))}
        </group>
      ))}

      {/* Cove lighting along the back and side walls. */}
      <mesh position={[0, 2.85, -10.94]}>
        <boxGeometry args={[20, 0.035, 0.035]} />
        <meshBasicMaterial color="#4E8FC7" transparent opacity={0.6} toneMapped={false} />
      </mesh>
      {[-12.94, 12.94].map((x) => (
        <mesh key={`cove-${x}`} position={[x, 2.85, 0]}>
          <boxGeometry args={[0.035, 0.035, 17]} />
          <meshBasicMaterial color="#3E7CB1" transparent opacity={0.5} toneMapped={false} />
        </mesh>
      ))}

      {/* Back wall: visible, panel-seamed, with a header band above the video wall */}
      <mesh position={[0, 3.6, -11.05]}>
        <boxGeometry args={[26, 7.2, 0.14]} />
        <meshStandardMaterial color="#141E31" roughness={0.72} metalness={0.25} />
      </mesh>
      {Array.from({ length: 13 }).map((_, i) => (
        <mesh key={`seam-${i}`} position={[-12 + i * 2, 3.6, -10.97]}>
          <boxGeometry args={[0.02, 7.2, 0.02]} />
          <meshBasicMaterial color="#1A2740" />
        </mesh>
      ))}
      <mesh position={[0, 5.95, -10.96]}>
        <boxGeometry args={[17.4, 0.06, 0.02]} />
        <meshBasicMaterial color="#42D6C5" transparent opacity={0.4} />
      </mesh>
      <VideoWall position={[0, 3.5, -10.82]} />

      {/* ---------- CEILING FRAME ---------- */}
      <CeilingTruss />

      {/* ---------- PLATFORMS AND ROOMS ---------- */}
      <CommandDais />
      <BriefingRoom />
      <WindowWall />
      <BreakArea />
      <ServerRacks />
      <PrinterStation />
      <WallClock />

      {/* ---------- FACILITIES ---------- */}
      <Plant position={[-11.6, 0, -9.2]} scale={1.1} />
      <Plant position={[11.6, 0, -9.2]} scale={1.1} />
      <Plant position={[-11.8, 0, 8.5]} scale={0.95} />
      <Plant position={[11.8, 0, 8.5]} scale={0.95} />

      {/* Soft occlusion under the larger furniture. */}
      <SoftShadow position={[-8.5, 0.012, -9.6]} scale={4.4} opacity={0.4} />
      <SoftShadow position={[9.0, 0.012, -9.4]} scale={2.2} opacity={0.35} />
      <SoftShadow position={[9.5, 0.012, 6.8]} scale={4.8} opacity={0.28} />
    </group>
  );
}

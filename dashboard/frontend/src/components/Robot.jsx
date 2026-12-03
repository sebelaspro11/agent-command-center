import { useEffect, useMemo, useRef } from "react";
import { useFrame } from "@react-three/fiber";
import { Text, Billboard } from "@react-three/drei";
import * as THREE from "three";

const STATUS_COLORS = {
  IDLE: "#94A3B8",
  WORKING: "#22C55E",
  THINKING: "#F59E0B",
};

function lerpAngle(current, target, alpha) {
  let diff = ((target - current + Math.PI) % (Math.PI * 2)) - Math.PI;
  if (diff < -Math.PI) diff += Math.PI * 2;
  return current + diff * alpha;
}

export default function Robot({
  position = [0, 0, 0],
  islandCenter = [0, 0, 0],
  color = "#42D6C5",
  scale = 1,
  name = "OSINT Agent",
  role = "Intelligence Operator",
  status = "IDLE",
}) {
  const rootRef = useRef();
  const bodyRef = useRef();
  const headRef = useRef();
  const leftArmRef = useRef();
  const rightArmRef = useRef();
  const leftLegRef = useRef();
  const rightLegRef = useRef();
  const chestMatRef = useRef();

  const phaseOffset = useMemo(
    () => (name.split("").reduce((acc, ch) => acc + ch.charCodeAt(0), 0) % 17) * 0.37,
    [name]
  );

  // Compute safe island waypoints relative to the island center (radius ~1.78, workstation at [-0.55, -0.55]).
  const waypoints = useMemo(() => {
    const [cx, , cz] = islandCenter;
    const [hx, hy, hz] = position;

    // Direction toward central Command island (for specialists) or front-right (for COMMAND).
    const distFromOrigin = Math.hypot(cx, cz);
    const dirX = distFromOrigin > 0.1 ? -cx / distFromOrigin : 0.7;
    const dirZ = distFromOrigin > 0.1 ? -cz / distFromOrigin : -0.7;

    return {
      home: new THREE.Vector3(hx, hy, hz),
      workstation: new THREE.Vector3(cx + 0.15, hy, cz - 0.35),
      bridgeEdge: new THREE.Vector3(cx + dirX * 1.1, hy, cz + dirZ * 1.1),
      workstationLookTarget: new THREE.Vector3(cx - 0.55, hy, cz - 0.55),
    };
  }, [islandCenter[0], islandCenter[1], islandCenter[2], position[0], position[1], position[2]]);

  // Initialize root position once so React re-renders on status change never snap the robot back.
  const initializedRef = useRef(false);
  useEffect(() => {
    if (rootRef.current && !initializedRef.current) {
      rootRef.current.position.copy(waypoints.home);
      initializedRef.current = true;
    }
  }, [waypoints.home]);

  const targetVecRef = useRef(new THREE.Vector3());
  const statusColor = STATUS_COLORS[status] || STATUS_COLORS.IDLE;

  useFrame((state, rawDelta) => {
    const dt = Math.min(rawDelta, 0.05);
    const t = state.clock.elapsedTime + phaseOffset;

    if (!rootRef.current) return;

    const currentPos = rootRef.current.position;
    const targetPos = targetVecRef.current;
    let isTypingAtDesk = false;
    let moveSpeed = 2.4;

    if (status === "WORKING") {
      // 4-phase loop (~9s cycle): walk to workstation -> type at monitor -> walk to bridge edge -> walk home.
      const cycle = (t * 0.45) % 4;
      if (cycle < 1.0) {
        targetPos.copy(waypoints.workstation);
      } else if (cycle < 2.1) {
        targetPos.copy(waypoints.workstation);
        isTypingAtDesk = currentPos.distanceTo(waypoints.workstation) < 0.18;
      } else if (cycle < 3.05) {
        targetPos.copy(waypoints.bridgeEdge);
      } else {
        targetPos.copy(waypoints.home);
      }
      moveSpeed = 3.2;
    } else if (status === "THINKING") {
      // Pace smoothly on the clear half of the island while analyzing.
      const [cx, , cz] = islandCenter;
      targetPos.set(
        cx + 0.38 + Math.cos(t * 1.25) * 0.58,
        waypoints.home.y,
        cz + 0.38 + Math.sin(t * 1.25) * 0.58
      );
      moveSpeed = 2.4;
    } else {
      targetPos.copy(waypoints.home);
      moveSpeed = 2.6;
    }

    const dx = targetPos.x - currentPos.x;
    const dz = targetPos.z - currentPos.z;
    const dist = Math.hypot(dx, dz);
    const isWalking = dist > 0.05;

    if (isWalking) {
      const step = Math.min(1, dt * moveSpeed);
      currentPos.x = THREE.MathUtils.lerp(currentPos.x, targetPos.x, step);
      currentPos.z = THREE.MathUtils.lerp(currentPos.z, targetPos.z, step);
      const desiredYaw = Math.atan2(dx, dz);
      rootRef.current.rotation.y = lerpAngle(rootRef.current.rotation.y, desiredYaw, Math.min(1, dt * 8));
    } else if (isTypingAtDesk) {
      const lookDx = waypoints.workstationLookTarget.x - currentPos.x;
      const lookDz = waypoints.workstationLookTarget.z - currentPos.z;
      const deskYaw = Math.atan2(lookDx, lookDz);
      rootRef.current.rotation.y = lerpAngle(rootRef.current.rotation.y, deskYaw, Math.min(1, dt * 7));
    } else if (status === "IDLE") {
      rootRef.current.rotation.y = lerpAngle(rootRef.current.rotation.y, 0, Math.min(1, dt * 4));
    }

    // Limb & body animation
    const walkFreq = status === "WORKING" ? 11 : 7;
    const walkAmp = isWalking ? (status === "WORKING" ? 0.65 : 0.45) : 0;

    if (leftLegRef.current) {
      leftLegRef.current.rotation.x = isWalking
        ? Math.sin(t * walkFreq) * walkAmp
        : THREE.MathUtils.lerp(leftLegRef.current.rotation.x, 0, dt * 8);
    }
    if (rightLegRef.current) {
      rightLegRef.current.rotation.x = isWalking
        ? -Math.sin(t * walkFreq) * walkAmp
        : THREE.MathUtils.lerp(rightLegRef.current.rotation.x, 0, dt * 8);
    }

    if (bodyRef.current) {
      const bounce = isWalking
        ? Math.abs(Math.sin(t * walkFreq)) * 0.065
        : status === "WORKING"
          ? Math.sin(t * 6) * 0.03
          : Math.sin(t * 1.6) * 0.012;
      bodyRef.current.position.y = 0.85 + bounce;
      bodyRef.current.rotation.x = isWalking ? 0.1 : isTypingAtDesk ? 0.08 : 0;
    }

    if (headRef.current) {
      headRef.current.rotation.y =
        status === "THINKING"
          ? Math.sin(t * 2.2) * 0.55
          : isTypingAtDesk
            ? Math.sin(t * 3.5) * 0.2
            : Math.sin(t * 0.8) * 0.12;

      headRef.current.rotation.z =
        status === "THINKING" ? Math.sin(t * 1.8) * 0.14 : Math.sin(t * 1.2) * 0.03;
    }

    if (leftArmRef.current) {
      if (isTypingAtDesk) {
        leftArmRef.current.rotation.x = -0.85 + Math.sin(t * 16) * 0.25;
        leftArmRef.current.rotation.z = 0.15;
      } else if (isWalking) {
        leftArmRef.current.rotation.x = -Math.sin(t * walkFreq) * walkAmp * 0.85;
        leftArmRef.current.rotation.z = 0.18;
      } else {
        leftArmRef.current.rotation.x = THREE.MathUtils.lerp(leftArmRef.current.rotation.x, 0, dt * 6);
        leftArmRef.current.rotation.z = 0.12 + Math.sin(t * 1.6) * 0.04;
      }
    }

    if (rightArmRef.current) {
      if (isTypingAtDesk) {
        rightArmRef.current.rotation.x = -0.85 - Math.sin(t * 16) * 0.25;
        rightArmRef.current.rotation.z = -0.15;
      } else if (isWalking) {
        rightArmRef.current.rotation.x = Math.sin(t * walkFreq) * walkAmp * 0.85;
        rightArmRef.current.rotation.z = -0.18;
      } else {
        rightArmRef.current.rotation.x = THREE.MathUtils.lerp(rightArmRef.current.rotation.x, 0, dt * 6);
        rightArmRef.current.rotation.z = -0.12 - Math.sin(t * 1.6) * 0.04;
      }
    }

    if (chestMatRef.current) {
      chestMatRef.current.emissiveIntensity =
        status === "WORKING"
          ? 1.8 + Math.sin(t * 8) * 0.6
          : status === "THINKING"
            ? 1.4 + Math.sin(t * 4) * 0.4
            : 0.7;
    }
  });

  return (
    <group ref={rootRef} scale={scale}>
      {/* ROBOT LEGS (pivoted at hip for walking) */}
      <group ref={leftLegRef} position={[-0.16, 0.52, 0]}>
        <mesh position={[0, -0.24, 0]}>
          <capsuleGeometry args={[0.07, 0.22, 4, 8]} />
          <meshStandardMaterial color="#8B9BAA" />
        </mesh>
      </group>

      <group ref={rightLegRef} position={[0.16, 0.52, 0]}>
        <mesh position={[0, -0.24, 0]}>
          <capsuleGeometry args={[0.07, 0.22, 4, 8]} />
          <meshStandardMaterial color="#8B9BAA" />
        </mesh>
      </group>

      {/* ROBOT BODY */}
      <group ref={bodyRef} position={[0, 0.85, 0]}>
        <mesh>
          <boxGeometry args={[0.48, 0.48, 0.32]} />
          <meshStandardMaterial
            color="#DCE6ED"
            metalness={0.45}
            roughness={0.35}
          />
        </mesh>

        {/* CHEST LIGHT */}
        <mesh position={[0, 0, 0.17]}>
          <boxGeometry args={[0.25, 0.16, 0.025]} />
          <meshStandardMaterial
            ref={chestMatRef}
            color={status === "IDLE" ? color : statusColor}
            emissive={status === "IDLE" ? color : statusColor}
            emissiveIntensity={1.5}
          />
        </mesh>

        {/* LEFT ARM */}
        <group ref={leftArmRef} position={[-0.29, 0.12, 0]}>
          <mesh position={[0, -0.13, 0]}>
            <capsuleGeometry args={[0.055, 0.2, 4, 8]} />
            <meshStandardMaterial color="#AEBEC9" />
          </mesh>
        </group>

        {/* RIGHT ARM */}
        <group ref={rightArmRef} position={[0.29, 0.12, 0]}>
          <mesh position={[0, -0.13, 0]}>
            <capsuleGeometry args={[0.055, 0.2, 4, 8]} />
            <meshStandardMaterial color="#AEBEC9" />
          </mesh>
        </group>

        {/* ROBOT HEAD */}
        <group ref={headRef} position={[0, 0.38, 0]}>
          <mesh>
            <sphereGeometry args={[0.25, 24, 24]} />
            <meshStandardMaterial
              color="#E7EDF2"
              metalness={0.35}
              roughness={0.3}
            />
          </mesh>

          {/* LEFT EYE */}
          <mesh position={[-0.09, 0.015, 0.21]}>
            <sphereGeometry args={[0.035, 12, 12]} />
            <meshStandardMaterial
              color={color}
              emissive={color}
              emissiveIntensity={2}
            />
          </mesh>

          {/* RIGHT EYE */}
          <mesh position={[0.09, 0.015, 0.21]}>
            <sphereGeometry args={[0.035, 12, 12]} />
            <meshStandardMaterial
              color={color}
              emissive={color}
              emissiveIntensity={2}
            />
          </mesh>
        </group>
      </group>

      {/* GROUND SHADOW */}
      <mesh
        position={[0, 0.015, 0]}
        rotation={[-Math.PI / 2, 0, 0]}
      >
        <circleGeometry args={[0.32, 24]} />
        <meshBasicMaterial
          color="#000000"
          transparent
          opacity={0.18}
        />
      </mesh>

      {/* AGENT NAME AND STATUS */}
      <Billboard position={[0, 2.05, 0]}>
        <Text
          position={[0, 0.22, 0]}
          fontSize={0.16}
          color="white"
          anchorX="center"
          anchorY="middle"
          outlineWidth={0.005}
          outlineColor="#050817"
        >
          {name}
        </Text>

        <Text
          position={[0, 0.04, 0]}
          fontSize={0.09}
          color={color}
          anchorX="center"
          anchorY="middle"
        >
          {role}
        </Text>

        <mesh position={[0, -0.16, -0.02]}>
          <planeGeometry args={[0.85, 0.19]} />
          <meshBasicMaterial
            color="#111827"
            transparent
            opacity={0.9}
          />
        </mesh>

        <mesh position={[-0.31, -0.16, 0]}>
          <circleGeometry args={[0.035, 16]} />
          <meshBasicMaterial color={statusColor} />
        </mesh>

        <Text
          position={[0.04, -0.16, 0]}
          fontSize={0.09}
          color={statusColor}
          anchorX="center"
          anchorY="middle"
        >
          {status}
        </Text>
      </Billboard>
    </group>
  );
}

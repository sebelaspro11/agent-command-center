import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

import Worker from "./Worker";
import Walker from "./Walker";
import Workstation from "./Workstation";
import Facility from "./Facility";
import NamePlate from "./NamePlate";
import { ROLE_ORDER, ROLE_PROFILES, getProfile } from "../lib/roster";

// Agent layout comes from the role profiles so position, colour and subtitle
// live in one table. The exports keep the shape App.jsx already consumes.
export const DEPARTMENTS = ROLE_ORDER.map((name) => {
  const profile = ROLE_PROFILES[name];
  return {
    name,
    subtitle: profile.subtitle,
    color: profile.color,
    position: profile.position,
  };
});

export const COMMAND = {
  name: "COMMAND",
  subtitle: ROLE_PROFILES.COMMAND.subtitle,
  color: ROLE_PROFILES.COMMAND.color,
  position: ROLE_PROFILES.COMMAND.position,
};

export const ALL_AGENTS = [COMMAND, ...DEPARTMENTS];

const OVERVIEW = {
  cameraPos: [-0.5, 5.6, 12.4],
  lookAt: [-0.2, 0.9, -2.8],
};

// The command desk sits on a low dais so the lead reads as overseeing the floor
// rather than sitting in the same row as the specialists. Kept in sync with
// Facility.jsx, which draws the platform.
const COMMAND_DAIS_Y = 0.16;

const MAX_EVENTS = 8;

/** "step 15  ·  read_file  ·  terminal" — only from fields the feed sent. */
function metaLine(meta) {
  if (!meta) return null;
  const parts = [];
  if (Number.isFinite(meta.iteration)) parts.push(`step ${meta.iteration}`);
  const tools = (meta.tools || []).filter(Boolean).slice(0, 2);
  if (tools.length) parts.push(tools.join(" · "));
  return parts.length ? parts.join("   ·   ") : null;
}

function clockLabel(iso) {
  const date = iso ? new Date(iso) : new Date();
  if (Number.isNaN(date.getTime())) return "--:--:--";
  return date.toLocaleTimeString([], { hour12: false });
}

// --------------------------------------------------
// CAMERA
// --------------------------------------------------

function CameraRig({ focus }) {
  const { camera, controls } = useThree();
  const activeRef = useRef(false);

  useEffect(() => {
    if (focus) activeRef.current = true;
  }, [focus]);

  useFrame((_, rawDelta) => {
    if (!activeRef.current || !controls || !focus) return;

    // Exponential smoothing measured in seconds, not per-frame steps. A clamped
    // per-frame lerp moves at a different speed on every machine: on a slow
    // renderer a 0.25 s frame was being treated as 0.05 s, so the flight to the
    // desk took several times longer than it should.
    const dt = Math.min(rawDelta, 0.2);
    const k = 1 - Math.exp(-3.4 * dt);

    const desired = new THREE.Vector3(...focus.cameraPos);
    const look = new THREE.Vector3(...focus.lookAt);

    camera.position.lerp(desired, k);
    controls.target.lerp(look, k);
    controls.update();

    if (camera.position.distanceTo(desired) < 0.06) activeRef.current = false;
  });

  return null;
}

// --------------------------------------------------
// ENVIRONMENT
// --------------------------------------------------

/**
 * Image-based lighting from a neutral room. PBR metal, glass and fabric pick up
 * a believable reflection instead of reading as flat painted polygons, and it
 * costs one prefilter at mount rather than a cube camera every frame.
 */
function SceneEnvironment() {
  const gl = useThree((state) => state.gl);
  const scene = useThree((state) => state.scene);

  useEffect(() => {
    const pmrem = new THREE.PMREMGenerator(gl);
    const room = new RoomEnvironment();
    const env = pmrem.fromScene(room, 0.04).texture;
    scene.environment = env;
    scene.environmentIntensity = 0.45;

    return () => {
      scene.environment = null;
      env.dispose();
      pmrem.dispose();
      room.dispose();
    };
  }, [gl, scene]);

  return null;
}

// --------------------------------------------------
// STATION
// --------------------------------------------------

function Station({ agent, status, activity, meta, screens, selected, hovered, onSelect, onHover, layout }) {
  const [x, z] = agent.position;
  // Outer desks fan in toward the centre of the video wall. A parallel grid
  // reads as a diagram; a shallow fan reads as a room laid out around a screen.
  const rotY = layout === "command" ? 0 : x * 0.028;
  const baseY = layout === "command" ? COMMAND_DAIS_Y : 0;
  const profile = getProfile(agent.name);

  const handleOver = useCallback(
    (e) => {
      e.stopPropagation();
      onHover(agent.name);
      document.body.style.cursor = "pointer";
    },
    [agent.name, onHover]
  );

  const handleOut = useCallback(
    (e) => {
      e.stopPropagation();
      onHover(null);
      document.body.style.cursor = "auto";
    },
    [onHover]
  );

  return (
    <group position={[x, baseY, z]} rotation={[0, rotY, 0]}>
      <group onPointerOver={handleOver} onPointerOut={handleOut} onClick={(e) => { e.stopPropagation(); onSelect(agent.name); }}>
        <Workstation
          color={agent.color}
          status={status}
          hovered={hovered}
          selected={selected}
          layout={layout}
          profile={profile}
          screens={screens}
        />
        <group position={[0, 0, 0.44]} rotation={[0, Math.PI, 0]}>
          <Worker
            status={status}
            accent={agent.color}
            profile={profile}
            seed={x > 0 ? Math.round(x * 7) : Math.round(-x * 11 + 3)}
            scale={layout === "command" ? 1.05 : 1}
          />
        </group>
        <NamePlate
          name={agent.name}
          status={status}
          activity={activity}
          tag={profile.tag}
          color={agent.color}
          meta={metaLine(meta)}
          y={layout === "command" ? 2.16 : 2.02}
        />
      </group>
    </group>
  );
}

// --------------------------------------------------
// SCENE
// --------------------------------------------------

const WALKER_ROUTES = [
  {
    // Inner aisle between the two analyst rows.
    path: [
      [-7.2, -1.7],
      [7.2, -1.7],
      [7.2, 0.3],
      [-7.2, 0.3],
    ],
    pauseAt: [1],
    seed: 2,
    speed: 0.72,
    suit: "#202A3E",
    carry: "tablet",
  },
  {
    // Right-hand perimeter aisle: clear of every desk and chair.
    path: [
      [8.5, 4.6],
      [8.5, -8.0],
      [7.9, -8.0],
      [7.9, 4.6],
    ],
    pauseAt: [1],
    seed: 5,
    speed: 0.62,
    suit: "#18202F",
    carry: "folder",
  },
];

/** Screen spec for one agent's own desk, shared by both monitors. */
function agentScreen(agent, status, activity, meta, kind) {
  const profile = getProfile(agent.name);
  return {
    kind,
    agentName: agent.name,
    subtitle: profile.subtitle,
    tag: profile.tag,
    color: agent.color,
    status,
    activity,
    tools: (meta && meta.tools) || [],
    iteration: meta && Number.isFinite(meta.iteration) ? meta.iteration : null,
    lastEvent: (meta && meta.lastEvent) || null,
  };
}

function SceneContent({ statuses, activities, meta, events, selected, hovered, onSelect, onHover }) {
  const activeCount = useMemo(
    () => Object.values(statuses).filter((s) => s && s !== "IDLE").length,
    [statuses]
  );

  const focus = useMemo(() => {
    if (!selected) return OVERVIEW;
    const agent = ALL_AGENTS.find((a) => a.name === selected);
    if (!agent) return OVERVIEW;
    const [x, z] = agent.position;

    // The command desk is staged back from the floor, so it needs its own
    // framing: close enough that the three screens carry readable content.
    if (agent.name === "COMMAND") {
      return {
        cameraPos: [0, 2.25, -5.6],
        lookAt: [0, 1.25, -8.9],
      };
    }

    // Sitting slightly higher and further back keeps the agent's own nameplate
    // from filling the lower half of the frame as the camera settles.
    return {
      cameraPos: [x * 0.82, 2.9, z + 4.9],
      lookAt: [x, 1.15, z],
    };
  }, [selected]);

  // The board on the command-centre screen: every agent, including the lead.
  const floorBoard = useMemo(
    () =>
      ALL_AGENTS.map((agent) => ({
        name: agent.name,
        color: agent.color,
        status: statuses[agent.name] || "IDLE",
        activity: activities[agent.name] || null,
      })),
    [statuses, activities]
  );

  // The focus screen follows the selection, falling back to the busiest desk.
  const focusAgent = useMemo(() => {
    if (selected) {
      const agent = ALL_AGENTS.find((a) => a.name === selected);
      if (agent) return agent;
    }
    const ranked = ALL_AGENTS.filter((a) => (statuses[a.name] || "IDLE") !== "IDLE").sort((a, b) => {
      const aTime = new Date((meta[a.name] && meta[a.name].lastUpdated) || 0).getTime();
      const bTime = new Date((meta[b.name] && meta[b.name].lastUpdated) || 0).getTime();
      return bTime - aTime;
    });
    return ranked[0] || ALL_AGENTS[0];
  }, [selected, statuses, meta]);

  const commandScreens = useMemo(() => {
    const profile = getProfile(focusAgent.name);
    const focusMeta = meta[focusAgent.name] || {};
    return [
      { kind: "floor", color: COMMAND.color, agents: floorBoard, status: statuses.COMMAND || "IDLE" },
      {
        kind: "focus",
        color: profile.color,
        agentName: focusAgent.name,
        subtitle: profile.subtitle,
        status: statuses[focusAgent.name] || "IDLE",
        activity: activities[focusAgent.name] || null,
        tools: focusMeta.tools || [],
        iteration: Number.isFinite(focusMeta.iteration) ? focusMeta.iteration : null,
        lastEvent: focusMeta.lastEvent || null,
      },
      { kind: "feed", color: COMMAND.color, events },
    ];
  }, [floorBoard, focusAgent, statuses, activities, meta, events]);

  return (
    <>
      <color attach="background" args={["#05080F"]} />
      <fog attach="fog" args={["#05080F", 26, 56]} />

      <SceneEnvironment />

      <hemisphereLight args={["#A8C4E8", "#0A0F18", 0.7]} />
      <ambientLight intensity={0.32} />
      <directionalLight position={[7, 11, 9]} intensity={1.45} color="#DCE8FF" />
      <directionalLight position={[-5, 7, 12]} intensity={0.4} color="#9FB8D8" />
      <directionalLight position={[0, 8, -9]} intensity={0.5} color="#4E8FC7" />
      <pointLight position={[0, 4.8, 2]} intensity={12} color="#8FA9D6" distance={24} decay={2} />
      <pointLight position={[-9, 4.2, -2]} intensity={7} color="#5E86B8" distance={16} decay={2} />
      <pointLight position={[9, 4.2, -2]} intensity={7} color="#5E86B8" distance={16} decay={2} />

      <Facility />

      <Walker
        path={WALKER_ROUTES[0].path}
        pauseAt={WALKER_ROUTES[0].pauseAt}
        seed={WALKER_ROUTES[0].seed}
        speed={WALKER_ROUTES[0].speed * (activeCount > 0 ? 1.35 : 1)}
        suit={WALKER_ROUTES[0].suit}
        accent="#65A9FF"
        carry={WALKER_ROUTES[0].carry}
      />
      <Walker
        path={WALKER_ROUTES[1].path}
        pauseAt={WALKER_ROUTES[1].pauseAt}
        seed={WALKER_ROUTES[1].seed}
        speed={WALKER_ROUTES[1].speed * (activeCount > 0 ? 1.3 : 1)}
        suit={WALKER_ROUTES[1].suit}
        accent="#B58BFF"
        carry={WALKER_ROUTES[1].carry}
      />

      {ALL_AGENTS.map((agent) => {
        const isCommand = agent.name === "COMMAND";
        const status = statuses[agent.name] || "IDLE";
        const activity = activities[agent.name] || null;
        const agentMeta = meta[agent.name] || null;
        const profile = getProfile(agent.name);

        // Command gets the floor board, a focus panel and the event feed.
        // Every other desk gets its discipline screen plus its own live task.
        const screens = isCommand
          ? commandScreens
          : [
              agentScreen(agent, status, activity, agentMeta, profile.screen),
              agentScreen(agent, status, activity, agentMeta, "agent"),
            ];

        return (
          <Station
            key={agent.name}
            agent={agent}
            status={status}
            activity={activity}
            meta={agentMeta}
            screens={screens}
            selected={selected === agent.name}
            hovered={hovered === agent.name}
            onSelect={onSelect}
            onHover={onHover}
            layout={isCommand ? "command" : "standard"}
          />
        );
      })}

      <CameraRig focus={focus} />

      <OrbitControls
        makeDefault
        enableDamping
        dampingFactor={0.06}
        minDistance={1.8}
        maxDistance={30}
        maxPolarAngle={Math.PI / 2.15}
        target={OVERVIEW.lookAt}
      />
    </>
  );
}

// --------------------------------------------------
// WEBSOCKET + CANVAS
// --------------------------------------------------

const EMPTY_META = {};

export default function Scene3D({ onStateChange, selected, onSelect }) {
  const [statuses, setStatuses] = useState({});
  const [activities, setActivities] = useState({});
  const [meta, setMeta] = useState(EMPTY_META);
  const [events, setEvents] = useState([]);
  const [hovered, setHovered] = useState(null);

  const statusesRef = useRef({});
  const activitiesRef = useRef({});
  const metaRef = useRef(EMPTY_META);
  const eventsRef = useRef([]);
  const onStateChangeRef = useRef(onStateChange);

  useEffect(() => {
    onStateChangeRef.current = onStateChange;
  }, [onStateChange]);

  useEffect(() => {
    let socket;
    let reconnectTimer;
    let heartbeat;
    let stopped = false;

    function buildWebSocketUrl() {
      const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
      return `${wsProto}//${window.location.host}/ws`;
    }

    function notify(connected, lastEvent) {
      if (onStateChangeRef.current) {
        onStateChangeRef.current({
          connected,
          statuses: statusesRef.current,
          activities: activitiesRef.current,
          meta: metaRef.current,
          events: eventsRef.current,
          lastEvent,
        });
      }
    }

    function applyAgents(agents) {
      const nextStatuses = { ...statusesRef.current };
      const nextActivities = { ...activitiesRef.current };
      const nextMeta = { ...metaRef.current };

      for (const [agentId, agent] of Object.entries(agents)) {
        nextStatuses[agentId] = agent.status;
        nextActivities[agentId] = agent.activity || null;
        const previous = nextMeta[agentId] || {};
        nextMeta[agentId] = {
          tools: agent.tool_names || previous.tools || [],
          // The feed sends null iteration on tool events; keep the last known
          // step rather than blanking it.
          iteration: Number.isFinite(agent.iteration) ? agent.iteration : previous.iteration,
          lastEvent: agent.last_event || previous.lastEvent || null,
          lastUpdated: agent.last_updated || previous.lastUpdated || null,
        };
      }

      statusesRef.current = nextStatuses;
      activitiesRef.current = nextActivities;
      metaRef.current = nextMeta;
      setStatuses(nextStatuses);
      setActivities(nextActivities);
      setMeta(nextMeta);
    }

    function pushEvent(rawEvent) {
      if (!rawEvent || typeof rawEvent !== "object") return null;
      const agentId = rawEvent.agent_id || "—";
      const profile = getProfile(agentId);
      const label = rawEvent.activity || rawEvent.event || rawEvent.type || "event";
      const record = {
        time: clockLabel(rawEvent.timestamp),
        agent: agentId,
        color: profile.color,
        label,
      };
      const next = [...eventsRef.current, record].slice(-MAX_EVENTS);
      eventsRef.current = next;
      setEvents(next);

      // Let the HUD show the most recent typed event even before a state change.
      return label;
    }

    function connect() {
      socket = new WebSocket(buildWebSocketUrl());

      socket.onopen = () => {
        notify(true, null);
        heartbeat = setInterval(() => {
          if (socket.readyState === WebSocket.OPEN) {
            socket.send("ping");
          }
        }, 20000);
      };

      socket.onmessage = (message) => {
        try {
          const payload = JSON.parse(message.data);
          if (!payload.agents) return;

          applyAgents(payload.agents);
          // The first message on connect is a snapshot with no event attached;
          // only real events go into the command-centre feed.
          const eventLabel = payload.event ? pushEvent(payload.event) : null;
          notify(true, eventLabel);
        } catch (error) {
          console.error("[Hermes] Invalid event:", error);
        }
      };

      socket.onclose = () => {
        clearInterval(heartbeat);
        notify(false, null);
        if (!stopped) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      socket.onerror = () => socket.close();
    }

    connect();

    return () => {
      stopped = true;
      clearTimeout(reconnectTimer);
      clearInterval(heartbeat);
      if (socket) socket.close();
      document.body.style.cursor = "auto";
    };
  }, []);

  return (
    <Canvas
      camera={{ position: OVERVIEW.cameraPos, fov: 45, near: 0.1, far: 120 }}
      dpr={[1, 2]}
      shadows
      gl={{ antialias: true, alpha: false, powerPreference: "high-performance", toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.06 }}
      onPointerMissed={() => onSelect && onSelect(null)}
    >
      <SceneContent
        statuses={statuses}
        activities={activities}
        meta={meta}
        events={events}
        selected={selected}
        hovered={hovered}
        onSelect={onSelect}
        onHover={setHovered}
      />
    </Canvas>
  );
}

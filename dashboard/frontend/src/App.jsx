import React, { useCallback, useEffect, useMemo, useState } from "react";
import Scene3D, { ALL_AGENTS } from "./components/Scene3D";
import Tasking from "./components/Tasking";
import { describeAgent } from "./lib/roster";
import "./index.css";

const STATUS_LABEL = {
  IDLE: "Standby",
  WORKING: "Working",
  THINKING: "Analysing",
};

function statusClass(status) {
  if (status === "WORKING") return "is-working";
  if (status === "THINKING") return "is-thinking";
  return "is-idle";
}

/** "12s ago" / "3m 20s ago" — from the timestamp the feed sent. */
function elapsedLabel(iso, now) {
  if (!iso) return "—";
  const stamp = new Date(iso).getTime();
  if (!Number.isFinite(stamp)) return "—";
  const seconds = Math.max(0, Math.round((now - stamp) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ${seconds % 60}s ago`;
  return `${Math.floor(minutes / 60)}h ${minutes % 60}m ago`;
}

function App() {
  const [telemetry, setTelemetry] = useState({
    connected: false,
    statuses: {},
    activities: {},
    meta: {},
    events: [],
    lastEvent: null,
  });
  const [selected, setSelected] = useState(() => {
    if (typeof window === "undefined") return null;
    const name = new URLSearchParams(window.location.search).get("agent");
    return name && ALL_AGENTS.some((agent) => agent.name === name) ? name : null;
  });
  const [now, setNow] = useState(() => Date.now());

  // Elapsed times are the only thing on screen that moves without a new event.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const handleStateChange = useCallback(({ connected, statuses, activities, meta, events, lastEvent }) => {
    setTelemetry((prev) => ({
      connected,
      statuses: statuses || prev.statuses,
      activities: activities || prev.activities,
      meta: meta || prev.meta,
      events: events || prev.events,
      lastEvent: lastEvent || prev.lastEvent,
    }));
    if (statuses || activities) setNow(Date.now());
  }, []);

  const handleSelect = useCallback((name) => {
    setSelected((prev) => (prev === name ? null : name));
  }, []);

  const agents = useMemo(
    () =>
      ALL_AGENTS.map((agent) => {
        const meta = telemetry.meta[agent.name] || null;
        return {
          ...agent,
          status: telemetry.statuses[agent.name] || "IDLE",
          activity: telemetry.activities[agent.name] || null,
          meta,
        };
      }),
    [telemetry.statuses, telemetry.activities, telemetry.meta]
  );

  const activeCount = agents.filter((a) => a.status !== "IDLE").length;
  const selectedAgent = agents.find((a) => a.name === selected) || null;
  const described = selectedAgent ? describeAgent(selectedAgent.name, {
    status: selectedAgent.status,
    activity: selectedAgent.activity,
    tools: selectedAgent.meta ? selectedAgent.meta.tools : [],
    iteration: selectedAgent.meta ? selectedAgent.meta.iteration : null,
    lastEvent: selectedAgent.meta ? selectedAgent.meta.lastEvent : null,
  }) : null;

  return (
    <main className="command-centre">
      <Scene3D
        onStateChange={handleStateChange}
        selected={selected}
        onSelect={setSelected}
      />

      {/* ---------- HEADER ---------- */}
      <header className="dashboard-header">
        <div className="eyebrow">INTELLIGENCE OPERATIONS</div>
        <h1>OSINT COMMAND CENTRE</h1>
        <p>Multi-Agent Intelligence Environment</p>

        <div className="header-metrics">
          <div className="metric">
            <span className="metric-value">{activeCount}</span>
            <span className="metric-label">ACTIVE</span>
          </div>
          <div className="metric">
            <span className="metric-value">{agents.length}</span>
            <span className="metric-label">WORKERS</span>
          </div>
          <div className={`metric ${telemetry.connected ? "ok" : "down"}`}>
            <span className="metric-value">
              {telemetry.connected ? "LIVE" : "OFF"}
            </span>
            <span className="metric-label">FEED</span>
          </div>
        </div>
      </header>

      {/* ---------- ROSTER ---------- */}
      <aside className="roster">
        <div className="roster-title">
          <span>OPERATIONS FLOOR</span>
          <span className="roster-sub">click a worker to focus</span>
        </div>

        {agents.map((agent) => (
          <button
            key={agent.name}
            type="button"
            className={`roster-row ${statusClass(agent.status)} ${
              selected === agent.name ? "selected" : ""
            }`}
            onClick={() => handleSelect(agent.name)}
          >
            <span className="roster-dot" style={{ background: agent.color }} />
            <span className="roster-main">
              <span className="roster-name">{agent.name}</span>
              <span className="roster-role">{agent.subtitle}</span>
              {agent.status !== "IDLE" && (
                <span className="roster-activity" title={agent.activity || undefined}>
                  {agent.activity
                    ? agent.activity
                    : agent.meta && agent.meta.tools && agent.meta.tools.length
                      ? `Using ${agent.meta.tools.join(", ")}`
                      : "Active — no activity line in the feed"}
                </span>
              )}
            </span>
            <span className="roster-status">{STATUS_LABEL[agent.status] || agent.status}</span>
          </button>
        ))}
      </aside>

      {/* ---------- SELECTED DETAIL ---------- */}
      {selectedAgent && described && (
        <section className="detail-card" style={{ "--accent": selectedAgent.color }}>
          <div className="detail-head">
            <span className="detail-dot" />
            <div>
              <div className="detail-name">{selectedAgent.name}</div>
              <div className="detail-role">{selectedAgent.subtitle}</div>
            </div>
            <button
              type="button"
              className="detail-close"
              onClick={() => setSelected(null)}
              aria-label="Close"
            >
              ×
            </button>
          </div>

          <p className="detail-blurb">{described.profile.blurb}</p>

          <div className="detail-task">
            <span className="detail-task-label">CURRENT TASK</span>
            <p className={`detail-task-text ${described.hasActivity ? "" : "is-absent"}`}>
              {described.headline}
            </p>
            {described.chips.length > 0 && (
              <div className="chip-row">
                {described.chips.map((chip) => (
                  <span key={`${chip.kind}-${chip.label}`} className={`chip chip-${chip.kind}`}>
                    {chip.label}
                  </span>
                ))}
              </div>
            )}
          </div>

          <dl className="detail-grid">
            <div>
              <dt>State</dt>
              <dd>{STATUS_LABEL[selectedAgent.status] || selectedAgent.status}</dd>
            </div>
            <div>
              <dt>Phase</dt>
              <dd>{described.phase}</dd>
            </div>
            <div>
              <dt>Step</dt>
              <dd className="mono">
                {selectedAgent.meta && Number.isFinite(selectedAgent.meta.iteration)
                  ? selectedAgent.meta.iteration
                  : "—"}
              </dd>
            </div>
            <div>
              <dt>Last event</dt>
              <dd className="mono">
                {(selectedAgent.meta && selectedAgent.meta.lastEvent) || "—"}
              </dd>
            </div>
            <div>
              <dt>Updated</dt>
              <dd className="mono">
                {elapsedLabel(selectedAgent.meta && selectedAgent.meta.lastUpdated, now)}
              </dd>
            </div>
            <div>
              <dt>Link</dt>
              <dd>{telemetry.connected ? "Hermes live" : "reconnecting"}</dd>
            </div>
            <div className="detail-activity-row">
              <dt>Tools this step</dt>
              <dd className="detail-activity">
                {selectedAgent.meta && selectedAgent.meta.tools && selectedAgent.meta.tools.length
                  ? selectedAgent.meta.tools.join(", ")
                  : "None reported"}
              </dd>
            </div>
          </dl>

          <p className="detail-note">
            {selectedAgent.status === "WORKING"
              ? `${selectedAgent.name} is executing tool calls at the ${described.profile.desk.toLowerCase()}.`
              : selectedAgent.status === "THINKING"
                ? `${selectedAgent.name} is between steps, reasoning over what the last calls returned.`
                : `${selectedAgent.name} is at the ${described.profile.desk.toLowerCase()}, waiting for tasking.`}
          </p>
        </section>
      )}

      {/* ---------- LEGEND ---------- */}
      <div className="legend">
        <span className="legend-item"><i className="dot working" />Working</span>
        <span className="legend-item"><i className="dot thinking" />Analysing</span>
        <span className="legend-item"><i className="dot idle" />Standby</span>
      </div>

      {/* ---------- TASKING ---------- */}
      <Tasking />

      {/* ---------- FOOTER ---------- */}
      <div className="bottom-label">
        HERMES INTELLIGENCE SYSTEM
        <span> · </span>
        {typeof telemetry.lastEvent === "string" && telemetry.lastEvent
          ? `LAST EVENT: ${telemetry.lastEvent}`
          : "AWAITING TELEMETRY"}
        <span> · </span>
        {selected ? "OVERVIEW: FOCUSED" : "OVERVIEW: ALL STATIONS"}
      </div>
    </main>
  );
}

export default App;

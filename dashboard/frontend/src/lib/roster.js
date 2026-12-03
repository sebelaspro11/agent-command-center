/**
 * Role profiles — the single place that decides how an agent looks, moves and
 * reads on the floor.
 *
 * Appearance (suit, shirt, kit), behaviour (how the body moves while working)
 * and copy (role blurb, desk label) all come from this table, so a new
 * discipline is one entry rather than edits scattered across five components.
 *
 * Copy rules: `blurb` describes the role, never the current task. The current
 * task is only ever taken from the event feed, so nothing here can drift into
 * claiming an agent is doing something the feed did not report.
 */

export const ROLE_PROFILES = {
  COMMAND: {
    subtitle: "Lead Intelligence Agent",
    tag: "LEAD",
    color: "#A68BFF",
    position: [0, -8.6],
    suit: "#211B38",
    shirt: "#EDE9FF",
    trim: "#C9B8FF",
    kit: { headphones: true, epaulettes: true, tie: true, badge: true },
    // Behaviour: how the rig moves while this role is working.
    // lean  extra forward pitch · scan thinking head sweep · typeRate keys/s
    // hunch neck drop · glance idle look-away amplitude
    behaviour: { lean: 0.16, scan: 0.30, typeRate: 10, hunch: 0.03, glance: 0.16 },
    screen: "floor",
    blurb:
      "Runs the floor: tasks the specialists, reads what comes back, and decides the next move. Does not write the report itself.",
    desk: "Command desk",
  },

  SOCMINT: {
    subtitle: "Social Media Intelligence",
    tag: "SOCMINT",
    color: "#65A9FF",
    position: [-6.4, -4.9],
    suit: "#1C2A42",
    shirt: "#E8F1FF",
    trim: "#8FC0FF",
    kit: { headphones: true, mic: true, badge: true, tie: false },
    behaviour: { lean: 0.15, scan: 0.36, typeRate: 15, hunch: 0.02, glance: 0.46 },
    screen: "social",
    blurb:
      "Works public social platforms: accounts, posts and public discourse, with every record dated and linked.",
    desk: "Social desk",
  },

  "DARK WEB": {
    subtitle: "Dark Web Intelligence",
    tag: "DARKWEB",
    color: "#B58BFF",
    position: [-2.15, -5.15],
    suit: "#241C33",
    shirt: "#31264A",
    trim: "#C7A8FF",
    kit: { hood: true, visor: true, badge: true, tie: false, headphones: false },
    behaviour: { lean: 0.23, scan: 0.12, typeRate: 8, hunch: 0.12, glance: 0.08 },
    screen: "relay",
    blurb:
      "Reports on hidden services and closed forums. This floor has no Tor link, so the desk works public reporting about the source and says so.",
    desk: "Isolated desk",
  },

  COLLECTION: {
    subtitle: "Intelligence Collection",
    tag: "COLLECT",
    color: "#F0A46E",
    position: [2.15, -5.15],
    suit: "#2E2A22",
    shirt: "#DCE6F2",
    trim: "#F5C49A",
    kit: { vest: true, cap: true, badge: true, tie: false },
    behaviour: { lean: 0.14, scan: 0.44, typeRate: 13, hunch: 0.03, glance: 0.38 },
    screen: "sweep",
    blurb:
      "Sweeps open sources against the tasking brief and turns what survives into dated, URL-bearing collection records.",
    desk: "Collection desk",
  },

  VERIFICATION: {
    subtitle: "Source Verification",
    tag: "VERIFY",
    color: "#62D7CE",
    position: [6.4, -4.9],
    suit: "#1B3033",
    shirt: "#EAF6F5",
    trim: "#8FE7DF",
    kit: { glasses: true, badge: true, tie: false, headphones: false },
    behaviour: { lean: 0.17, scan: 0.56, typeRate: 12, hunch: 0.03, glance: 0.22 },
    screen: "grades",
    blurb:
      "Grades what collection produced — fact, claim by an interested party, or analytical judgement — in a child that did not gather it.",
    desk: "Verification desk",
  },

  ANALYSIS: {
    subtitle: "Intelligence Analysis",
    tag: "ANALYSIS",
    color: "#C6D77B",
    position: [-5.9, 2.6],
    suit: "#26301E",
    shirt: "#EDF2E2",
    trim: "#DCE9A2",
    kit: { glasses: true, rolledSleeves: true, badge: true, tie: false },
    behaviour: { lean: 0.15, scan: 0.30, typeRate: 14, hunch: 0.04, glance: 0.26 },
    screen: "analysis",
    blurb:
      "Tests what the graded findings mean, keeps contradictions visible, and records gaps as findings rather than failures.",
    desk: "Analysis desk",
  },

  "KNOWLEDGE GRAPH": {
    subtitle: "Entity & Link Analysis",
    tag: "LINKS",
    color: "#D78AC1",
    position: [0.0, 3.3],
    suit: "#2B1F2B",
    shirt: "#F6E9F3",
    trim: "#F0B6DE",
    kit: { halo: true, badge: true, tie: false, headphones: false },
    behaviour: { lean: 0.10, scan: 0.20, typeRate: 8, hunch: 0.0, glance: 0.14, lookUp: true },
    screen: "graph",
    blurb:
      "Maps entities and the links between them from graded findings only, so an unverified claim never becomes an edge.",
    desk: "Link desk",
  },

  REPORTING: {
    subtitle: "Intelligence Reporting",
    tag: "REPORT",
    color: "#E5C878",
    position: [5.9, 2.6],
    suit: "#2E2A1D",
    shirt: "#FBF6E6",
    trim: "#F2DFA4",
    kit: { tie: true, badge: true, tablet: true },
    behaviour: { lean: 0.14, scan: 0.34, typeRate: 11, hunch: 0.03, glance: 0.20 },
    screen: "draft",
    blurb:
      "Consolidates graded registers into the report, and is reviewed by the Lead before anything is called finished.",
    desk: "Reporting desk",
  },
};

export const ROLE_ORDER = [
  "SOCMINT",
  "DARK WEB",
  "COLLECTION",
  "VERIFICATION",
  "ANALYSIS",
  "KNOWLEDGE GRAPH",
  "REPORTING",
];

const FALLBACK = {
  subtitle: "Intelligence Operator",
  tag: "AGENT",
  color: "#9AA8C4",
  suit: "#1B2438",
  shirt: "#E8EDF4",
  trim: "#8FB0D8",
  kit: { badge: true, tie: true },
  behaviour: { lean: 0.16, scan: 0.30, typeRate: 12, hunch: 0.02, glance: 0.24 },
  screen: "focus",
  blurb: "An operator on the intelligence floor.",
  desk: "Desk",
};

/** Resolve a profile, never returning undefined. */
export function getProfile(name) {
  return ROLE_PROFILES[name] || { ...FALLBACK, subtitle: name };
}

/** The agents that sit on the floor, in seating order. */
export function floorAgents() {
  return ROLE_ORDER.map((name) => ({ name, ...ROLE_PROFILES[name] }));
}

/**
 * Turn a live agent state into the copy the HUD and the desk screens show.
 *
 * Everything below is derived from fields the event feed actually sent:
 * status, activity, tool_names, iteration, event. Nothing is inferred beyond
 * the status→phase wording, and an absent activity is reported as absent
 * rather than filled with plausible-sounding text.
 */
export function describeAgent(name, state = {}) {
  const profile = getProfile(name);
  const status = state.status || "IDLE";
  const activity = typeof state.activity === "string" ? state.activity.trim() : "";
  const tools = Array.isArray(state.tools) ? state.tools.filter(Boolean) : [];
  const iteration = Number.isFinite(state.iteration) ? state.iteration : null;
  const lastEvent = typeof state.lastEvent === "string" ? state.lastEvent : null;

  const headline = activity
    ? activity
    : tools.length
      ? `Using ${tools.join(", ")}`
      : status === "IDLE"
        ? "No live task — awaiting tasking."
        : "Active — the feed sent no activity line for this step.";

  const phase =
    status === "WORKING"
      ? "Executing"
      : status === "THINKING"
        ? "Reasoning between steps"
        : "Standing by";

  const chips = [];
  tools.forEach((tool) => chips.push({ kind: "tool", label: tool }));
  if (iteration != null) chips.push({ kind: "step", label: `step ${iteration}` });

  return {
    profile,
    status,
    phase,
    headline,
    chips,
    lastEvent,
    hasActivity: Boolean(activity),
  };
}

/** One-line desk sentence for a role, used where there is no activity to show. */
export function deskLine(profile) {
  return profile.desk || "Desk";
}

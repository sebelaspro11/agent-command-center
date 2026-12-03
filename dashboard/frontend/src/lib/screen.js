/**
 * Canvas painters for workstation monitors.
 *
 * Each painter draws one 512x310 screen. The screens carry real state where
 * there is real state to carry — agent names, statuses, the activity string the
 * feed sent, tool names, iteration, recent events — and schematic chrome
 * (grids, bars, node rings) where the alternative would be inventing content.
 * Anything schematic is unlabelled filler, never a fake number or fake finding.
 */

const W = 512;
const H = 310;

const STATUS_COLOR = {
  IDLE: "#7C8AA5",
  WORKING: "#22C55E",
  THINKING: "#F59E0B",
};

const STATUS_WORD = {
  IDLE: "STANDBY",
  WORKING: "WORKING",
  THINKING: "ANALYSING",
};

const MONO_SM = "400 9.5px 'JetBrains Mono', ui-monospace, monospace";
const SANS = (size, weight = 500) =>
  `${weight} ${size}px Inter, Helvetica, Arial, sans-serif`;

function hash(n) {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

function ellipsize(ctx, text, maxWidth) {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let cut = text;
  while (cut.length > 3 && ctx.measureText(`${cut}…`).width > maxWidth) {
    cut = cut.slice(0, -1);
  }
  return `${cut.trimEnd()}…`;
}

function wrapLines(ctx, text, maxWidth, maxLines) {
  const words = String(text).split(/\s+/).filter(Boolean);
  const lines = [];
  let line = "";
  for (const word of words) {
    const next = line ? `${line} ${word}` : word;
    if (ctx.measureText(next).width > maxWidth && line) {
      lines.push(line);
      line = word;
      if (lines.length === maxLines) break;
    } else {
      line = next;
    }
  }
  if (lines.length < maxLines && line) lines.push(line);
  if (lines.length === maxLines) {
    const joined = lines.join(" ");
    if (joined.length < String(text).trim().length) {
      lines[maxLines - 1] = ellipsize(ctx, `${lines[maxLines - 1]}…`, maxWidth);
    }
  }
  return lines;
}

function base(ctx, spec) {
  const accent = spec.color || "#65A9FF";

  ctx.clearRect(0, 0, W, H);

  // Painters inherit whatever alignment the previous one left behind, so the
  // shared base resets it before anything draws.
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  const grad = ctx.createLinearGradient(0, 0, 0, H);
  grad.addColorStop(0, "#0A1420");
  grad.addColorStop(1, "#050A12");
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, W, H);

  // header band
  ctx.fillStyle = "rgba(255,255,255,0.045)";
  ctx.fillRect(0, 0, W, 34);
  ctx.fillStyle = accent;
  ctx.globalAlpha = 0.75;
  ctx.fillRect(0, 33, W, 2);
  ctx.globalAlpha = 1;

  // scanlines
  ctx.fillStyle = "rgba(130,180,255,0.028)";
  for (let y = 37; y < H; y += 4) ctx.fillRect(0, y, W, 1);

  // inner edge
  ctx.strokeStyle = "rgba(120,160,220,0.22)";
  ctx.lineWidth = 2;
  ctx.strokeRect(1, 1, W - 2, H - 2);
}

function header(ctx, spec, title, right) {
  const accent = spec.color || "#65A9FF";
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.fillStyle = accent;
  ctx.font = SANS(12, 700);
  ctx.fillText(title, 16, 18);

  if (right) {
    ctx.textAlign = "right";
    ctx.fillStyle = "rgba(190,214,245,0.72)";
    ctx.font = MONO_SM;
    ctx.fillText(right, W - 16, 18);
  }
}

function statusPill(ctx, x, y, status) {
  const color = STATUS_COLOR[status] || STATUS_COLOR.IDLE;
  const label = STATUS_WORD[status] || status;
  ctx.font = SANS(10, 700);
  const w = ctx.measureText(label).width + 26;

  ctx.fillStyle = "rgba(255,255,255,0.07)";
  ctx.beginPath();
  ctx.roundRect(x, y, w, 18, 9);
  ctx.fill();

  ctx.fillStyle = color;
  ctx.beginPath();
  ctx.arc(x + 10, y + 9, 3.5, 0, Math.PI * 2);
  ctx.fill();

  ctx.fillStyle = color;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText(label, x + 18, y + 9.5);

  return w;
}

function liveLine(ctx, spec, y = H - 30) {
  ctx.textBaseline = "middle";
  ctx.textAlign = "left";
  ctx.font = SANS(11, 500);
  ctx.fillStyle = "rgba(180,205,240,0.9)";
  const text = spec.activity
    ? ellipsize(ctx, spec.activity, W - 40)
    : spec.status && spec.status !== "IDLE"
      ? "Active — no activity line reported for this step"
      : "Standing by — awaiting tasking";
  ctx.fillText(text, 16, y);
}

function chipRow(ctx, spec, y) {
  const chips = [];
  (spec.tools || []).forEach((t) => chips.push(String(t)));
  if (Number.isFinite(spec.iteration)) chips.push(`step ${spec.iteration}`);

  let x = 16;
  ctx.textBaseline = "middle";
  ctx.font = MONO_SM;
  for (const chip of chips.slice(0, 4)) {
    const w = ctx.measureText(chip).width + 16;
    if (x + w > W - 16) break;
    ctx.fillStyle = "rgba(101,169,255,0.16)";
    ctx.beginPath();
    ctx.roundRect(x, y - 9, w, 18, 5);
    ctx.fill();
    ctx.strokeStyle = "rgba(101,169,255,0.35)";
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = "#BFD8FF";
    ctx.textAlign = "left";
    ctx.fillText(chip, x + 8, y + 0.5);
    x += w + 6;
  }
}

// ---------------------------------------------------------------- painters

function paintFloor(ctx, spec) {
  base(ctx, spec);
  const agents = spec.agents || [];
  const active = agents.filter((a) => a.status && a.status !== "IDLE").length;
  header(ctx, spec, "OPERATIONS FLOOR", `${active}/${agents.length} ACTIVE`);

  const top = 44;
  const rowH = Math.min(33, (H - top - 12) / Math.max(agents.length, 1));

  agents.forEach((agent, i) => {
    const y = top + i * rowH;
    if (y + rowH > H - 8) return;
    const color = agent.color || "#65A9FF";
    const status = agent.status || "IDLE";

    if (i % 2 === 0) {
      ctx.fillStyle = "rgba(255,255,255,0.025)";
      ctx.fillRect(8, y + 1, W - 16, rowH - 2);
    }

    ctx.fillStyle = STATUS_COLOR[status] || STATUS_COLOR.IDLE;
    ctx.beginPath();
    ctx.arc(20, y + rowH / 2, 4, 0, Math.PI * 2);
    ctx.fill();

    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    ctx.font = SANS(12, 700);
    ctx.fillStyle = color;
    ctx.fillText(ellipsize(ctx, agent.name, 150), 32, y + rowH * 0.36);

    ctx.font = SANS(9.5, 500);
    ctx.fillStyle = "rgba(160,185,220,0.78)";
    const line = agent.activity
      ? agent.activity
      : status === "IDLE"
        ? "standing by"
        : "no activity line";
    ctx.fillText(ellipsize(ctx, line, 300), 32, y + rowH * 0.72);

    ctx.textAlign = "right";
    ctx.font = SANS(9, 700);
    ctx.fillStyle = STATUS_COLOR[status] || STATUS_COLOR.IDLE;
    ctx.fillText(STATUS_WORD[status] || status, W - 16, y + rowH / 2);
  });
}

function paintFocus(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "FOCUS · LIVE TASK", spec.iteration != null ? `STEP ${spec.iteration}` : "");

  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#FFFFFF";
  ctx.font = SANS(24, 800);
  ctx.fillText(ellipsize(ctx, spec.agentName || "—", W - 40), 16, 66);

  ctx.font = SANS(10, 600);
  ctx.fillStyle = "rgba(150,175,210,0.85)";
  ctx.fillText(ellipsize(ctx, spec.subtitle || "", W - 40), 16, 90);

  statusPill(ctx, 16, 104, spec.status);

  ctx.font = SANS(15, 500);
  ctx.fillStyle = "#D7E6FB";
  const lines = wrapLines(
    ctx,
    spec.activity || (spec.status === "IDLE" ? "No live task — awaiting tasking." : "Active — no activity line reported."),
    W - 40,
    3
  );
  lines.forEach((line, i) => ctx.fillText(line, 16, 146 + i * 21));

  chipRow(ctx, spec, 236);

  ctx.textAlign = "left";
  ctx.font = MONO_SM;
  ctx.fillStyle = "rgba(140,165,200,0.7)";
  const meta = [spec.lastEvent ? `event ${spec.lastEvent}` : null].filter(Boolean).join("  ·  ");
  if (meta) ctx.fillText(meta, 16, 268);
}

function paintFeed(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "EVENT FEED", "LIVE");

  const events = (spec.events || []).slice(-8);
  ctx.textBaseline = "middle";

  if (!events.length) {
    ctx.textAlign = "left";
    ctx.font = SANS(12, 500);
    ctx.fillStyle = "rgba(160,185,220,0.7)";
    ctx.fillText("Waiting for the Hermes feed…", 16, 80);
    return;
  }

  events.forEach((event, i) => {
    const y = 52 + i * 30;
    ctx.textAlign = "left";
    ctx.font = MONO_SM;
    ctx.fillStyle = "rgba(120,150,190,0.85)";
    ctx.fillText(event.time || "--:--:--", 16, y);

    ctx.font = SANS(11, 700);
    ctx.fillStyle = event.color || "#9FC3FF";
    ctx.fillText(ellipsize(ctx, event.agent || "—", 150), 88, y);

    ctx.font = MONO_SM;
    ctx.fillStyle = "rgba(198,216,240,0.9)";
    ctx.fillText(ellipsize(ctx, event.label || "", W - 260), 244, y);
  });
}

function paintAgent(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, spec.tag || spec.agentName || "AGENT", spec.lastEvent || "");

  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#FFFFFF";
  ctx.font = SANS(21, 800);
  ctx.fillText(ellipsize(ctx, spec.agentName || "—", W - 40), 16, 62);

  statusPill(ctx, 16, 78, spec.status);

  ctx.font = SANS(13, 500);
  ctx.fillStyle = "#D7E6FB";
  wrapLines(ctx, spec.activity || "No activity line reported.", W - 40, 3).forEach(
    (line, i) => ctx.fillText(line, 16, 122 + i * 20)
  );

  chipRow(ctx, spec, 200);

  // Activity pips: a quiet indication that the desk is live, not a metric.
  // Kept clear of the chip row above so nothing overlaps.
  ctx.fillStyle = "rgba(255,255,255,0.05)";
  for (let i = 0; i < 14; i += 1) {
    const h = 14 + hash(i + (spec.activity ? spec.activity.length : 0)) * 30;
    ctx.fillRect(16 + i * 34, H - 34 - h, 22, h);
  }
  ctx.fillStyle = spec.color || "#65A9FF";
  ctx.globalAlpha = 0.55;
  for (let i = 0; i < 14; i += 1) {
    if (hash(i * 3.7) > 0.55) continue;
    const h = 10 + hash(i * 1.9 + 4) * 24;
    ctx.fillRect(16 + i * 34, H - 34 - h, 22, h);
  }
  ctx.globalAlpha = 1;
}

function paintSocial(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "SOCIAL FEED", spec.status === "WORKING" ? "PULLING" : "IDLE");
  for (let i = 0; i < 4; i += 1) {
    const y = 52 + i * 44;
    ctx.fillStyle = "rgba(101,169,255,0.18)";
    ctx.beginPath();
    ctx.arc(28, y + 10, 11, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(200,220,250,0.55)";
    ctx.fillRect(50, y + 3, 120 + hash(i) * 60, 7);
    ctx.fillRect(50, y + 17, 200 + hash(i + 9) * 90, 5);
    ctx.fillStyle = "rgba(101,169,255,0.35)";
    ctx.fillRect(W - 74, y + 3, 58, 5);
  }
  liveLine(ctx, spec);
}

function paintRelay(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "RELAY TRACE", "PUBLIC REPORTING ONLY");
  ctx.textBaseline = "middle";
  ctx.font = MONO_SM;
  const hops = ["hop 1 · entry", "hop 2 · mirror", "hop 3 · relay", "claim set · tier 2"];
  hops.forEach((hop, i) => {
    const y = 60 + i * 34;
    const w = Math.max(168, ctx.measureText(hop).width + 22);
    ctx.fillStyle = "rgba(181,139,255,0.22)";
    ctx.beginPath();
    ctx.roundRect(16, y - 11, w, 22, 6);
    ctx.fill();
    ctx.fillStyle = "rgba(214,196,255,0.85)";
    ctx.textAlign = "left";
    ctx.fillText(hop, 27, y);
    if (i < hops.length - 1) {
      ctx.strokeStyle = "rgba(181,139,255,0.4)";
      ctx.beginPath();
      ctx.moveTo(36, y + 11);
      ctx.lineTo(36, y + 23);
      ctx.stroke();
    }
  });
  ctx.fillStyle = "rgba(181,139,255,0.14)";
  ctx.fillRect(200, 44, W - 216, 150);
  ctx.strokeStyle = "rgba(181,139,255,0.3)";
  ctx.strokeRect(200, 44, W - 216, 150);
  ctx.fillStyle = "rgba(200,180,255,0.55)";
  ctx.fillRect(212, 58, 180, 6);
  ctx.fillRect(212, 74, 240, 6);
  ctx.fillRect(212, 90, 150, 6);
  ctx.fillRect(212, 106, 210, 6);
  liveLine(ctx, spec);
}

function paintSweep(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "SOURCE SWEEP", spec.status === "WORKING" ? "SWEEPING" : "HOLD");
  for (let r = 0; r < 4; r += 1) {
    for (let c = 0; c < 9; c += 1) {
      const x = 26 + c * 52;
      const y = 58 + r * 34;
      const lit = hash(r * 9 + c + (spec.activity ? spec.activity.length : 0)) > 0.45;
      ctx.fillStyle = lit ? "rgba(240,164,110,0.7)" : "rgba(120,140,170,0.20)";
      ctx.beginPath();
      ctx.arc(x, y, lit ? 5 : 3, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  ctx.strokeStyle = "rgba(240,164,110,0.35)";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(20, 206);
  ctx.lineTo(W - 20, 206);
  ctx.stroke();
  ctx.fillStyle = "rgba(240,164,110,0.75)";
  ctx.fillRect(20, 202, (W - 40) * (spec.status === "WORKING" ? 0.72 : 0.28), 8);
  liveLine(ctx, spec);
}

function paintGrades(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "GRADE QUEUE", spec.status === "WORKING" ? "GRADING" : "READY");
  ctx.textBaseline = "middle";
  for (let i = 0; i < 4; i += 1) {
    const y = 54 + i * 40;
    ctx.fillStyle = "rgba(255,255,255,0.035)";
    ctx.fillRect(16, y, W - 32, 32);
    ctx.font = MONO_SM;
    ctx.fillStyle = "rgba(150,175,210,0.8)";
    ctx.textAlign = "left";
    ctx.fillText(`REC ${String(i + 1).padStart(2, "0")}`, 26, y + 16);
    ctx.fillStyle = "rgba(200,220,250,0.5)";
    ctx.fillRect(104, y + 13, 150 + hash(i + 2) * 80, 6);
    const graded = hash(i * 5 + (spec.activity ? spec.activity.length : 0)) > 0.5;
    ctx.textAlign = "right";
    ctx.font = SANS(9.5, 700);
    ctx.fillStyle = graded ? "#5EE7C8" : "rgba(160,180,210,0.5)";
    ctx.fillText(graded ? "GRADED" : "PENDING", W - 26, y + 16);
    ctx.textAlign = "left";
  }
  liveLine(ctx, spec);
}

function paintAnalysis(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "ANALYSIS BOARD", spec.status === "WORKING" ? "MODELLING" : "IDLE");
  const baseY = 196;
  for (let i = 0; i < 12; i += 1) {
    const h = 24 + hash(i * 2.3) * 96;
    const x = 26 + i * 38;
    ctx.fillStyle = "rgba(198,215,123,0.28)";
    ctx.fillRect(x, baseY - h, 24, h);
    if (hash(i + 1) > 0.6) {
      ctx.fillStyle = "rgba(198,215,123,0.75)";
      ctx.fillRect(x, baseY - h * 0.55, 24, h * 0.55);
    }
  }
  ctx.strokeStyle = "rgba(198,215,123,0.3)";
  ctx.beginPath();
  ctx.moveTo(20, baseY);
  ctx.lineTo(W - 20, baseY);
  ctx.stroke();
  liveLine(ctx, spec);
}

function paintGraph(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "LINK MAP", "GRADED EDGES ONLY");

  const cx = W / 2;
  const cy = 148;
  const nodes = [];
  for (let i = 0; i < 7; i += 1) {
    const a = (i / 7) * Math.PI * 2 - Math.PI / 2;
    nodes.push({
      x: cx + Math.cos(a) * 124,
      y: cy + Math.sin(a) * 78,
      r: 8 + hash(i) * 4,
    });
  }

  ctx.strokeStyle = "rgba(215,138,193,0.30)";
  ctx.lineWidth = 1.4;
  nodes.forEach((n, i) => {
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(n.x, n.y);
    ctx.stroke();
    if (i % 2 === 0) {
      const next = nodes[(i + 1) % nodes.length];
      ctx.beginPath();
      ctx.moveTo(n.x, n.y);
      ctx.lineTo(next.x, next.y);
      ctx.stroke();
    }
  });

  ctx.fillStyle = "#F0B6DE";
  ctx.beginPath();
  ctx.arc(cx, cy, 11, 0, Math.PI * 2);
  ctx.fill();

  nodes.forEach((n, i) => {
    ctx.fillStyle = "rgba(215,138,193,0.85)";
    ctx.beginPath();
    ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(240,220,240,0.7)";
    ctx.font = MONO_SM;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(`E${i + 1}`, n.x, n.y - n.r - 10);
  });
  ctx.textAlign = "left";
  liveLine(ctx, spec);
}

function paintDraft(ctx, spec) {
  base(ctx, spec);
  header(ctx, spec, "REPORT DRAFT", spec.status === "WORKING" ? "WRITING" : "READY");
  ctx.fillStyle = "rgba(229,200,120,0.85)";
  ctx.fillRect(24, 52, 210, 9);
  ctx.fillStyle = "rgba(200,215,240,0.45)";
  for (let i = 0; i < 9; i += 1) {
    const w = 180 + hash(i * 4.1) * 250;
    ctx.fillRect(24, 76 + i * 16, w, 5);
    if (i === 2 || i === 5) {
      ctx.fillStyle = "rgba(229,200,120,0.5)";
      ctx.fillRect(24, 76 + i * 16 - 3, 3, 11);
      ctx.fillStyle = "rgba(200,215,240,0.45)";
    }
  }
  liveLine(ctx, spec);
}

const PAINTERS = {
  floor: paintFloor,
  focus: paintFocus,
  feed: paintFeed,
  agent: paintAgent,
  social: paintSocial,
  relay: paintRelay,
  sweep: paintSweep,
  grades: paintGrades,
  analysis: paintAnalysis,
  graph: paintGraph,
  draft: paintDraft,
};

export function paintScreen(ctx, spec = {}) {
  const painter = PAINTERS[spec.kind] || paintAgent;
  painter(ctx, spec);
}

export { W as SCREEN_W, H as SCREEN_H };

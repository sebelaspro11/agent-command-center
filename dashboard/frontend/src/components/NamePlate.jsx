import { useEffect, useMemo, useRef } from "react";
import { Billboard } from "@react-three/drei";
import * as THREE from "three";

const STATUS_COLORS = {
  IDLE: "#7C8AA5",
  WORKING: "#22C55E",
  THINKING: "#F59E0B",
};

const STATUS_TEXT = {
  IDLE: "STANDBY",
  WORKING: "WORKING",
  THINKING: "ANALYSING",
};

const PANEL_W = 640;
const PLANE_W = 1.42;

/** Shorten a string to fit maxWidth, appending an ellipsis. */
function fitText(ctx, text, maxWidth) {
  if (ctx.measureText(text).width <= maxWidth) return text;
  let cut = text;
  while (cut.length > 4 && ctx.measureText(`${cut}…`).width > maxWidth) {
    cut = cut.slice(0, -1);
  }
  return `${cut.trimEnd()}…`;
}

/** Wrap to at most maxLines, ellipsising the last line if it had to be cut. */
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
  if (lines.length === maxLines && lines.join(" ").length < String(text).trim().length) {
    lines[maxLines - 1] = fitText(ctx, `${lines[maxLines - 1]}…`, maxWidth);
  }
  return lines;
}

/**
 * Draw the label into a 2D canvas so no 3D font loading is needed.
 *
 * Layout, top to bottom: name, discipline tag, state, the activity line(s) the
 * feed sent, then a thin meta row (step number, tool names). The plate grows
 * with the description rather than dropping it, and an absent activity is
 * written as absent — never filled with a plausible-sounding task.
 */
function drawLabel({ name, tag, color, status, activity, meta }) {
  const hasActivity = Boolean(activity && activity.trim());
  const hasMeta = Boolean(meta && meta.trim());
  const W = PANEL_W;
  const H = hasActivity ? (hasMeta ? 292 : 258) : 196;

  const canvas = document.createElement("canvas");
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext("2d");

  // panel
  const r = 22;
  ctx.beginPath();
  ctx.moveTo(r, 18);
  ctx.lineTo(W - r, 18);
  ctx.quadraticCurveTo(W - 6, 18, W - 6, 18 + r);
  ctx.lineTo(W - 6, H - 18 - r);
  ctx.quadraticCurveTo(W - 6, H - 18, W - r, H - 18);
  ctx.lineTo(r, H - 18);
  ctx.quadraticCurveTo(6, H - 18, 6, H - 18 - r);
  ctx.lineTo(6, 18 + r);
  ctx.quadraticCurveTo(6, 18, r, 18);
  ctx.closePath();
  ctx.fillStyle = "rgba(8, 14, 26, 0.92)";
  ctx.fill();
  ctx.strokeStyle = "rgba(120, 158, 214, 0.35)";
  ctx.lineWidth = 3;
  ctx.stroke();

  // accent spine, tinted for the discipline
  ctx.fillStyle = color || "#65A9FF";
  ctx.globalAlpha = 0.9;
  ctx.fillRect(6, 40, 4, H - 80);
  ctx.globalAlpha = 1;

  // name
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = "#FFFFFF";
  ctx.font = "bold 46px Inter, Helvetica, Arial, sans-serif";
  ctx.fillText(fitText(ctx, name, W - 60), W / 2, 60);

  // discipline tag
  if (tag) {
    ctx.font = "600 19px Inter, Helvetica, Arial, sans-serif";
    ctx.fillStyle = color || "#8FB6D9";
    const spaced = Array.from(tag).join(" ");
    ctx.fillText(fitText(ctx, spaced, W - 80), W / 2, 94);
  }

  // status dot + text
  const statusColor = STATUS_COLORS[status] || STATUS_COLORS.IDLE;
  const statusText = STATUS_TEXT[status] || status;
  ctx.font = "bold 29px Inter, Helvetica, Arial, sans-serif";
  const textWidth = ctx.measureText(statusText).width;
  const totalWidth = textWidth + 34;
  const startX = (W - totalWidth) / 2;
  const statusY = 134;

  ctx.beginPath();
  ctx.arc(startX + 9, statusY, 9, 0, Math.PI * 2);
  ctx.fillStyle = statusColor;
  ctx.fill();

  ctx.textAlign = "left";
  ctx.fillStyle = statusColor;
  ctx.fillText(statusText, startX + 30, statusY + 2);

  // activity: what this analyst is doing right now
  if (hasActivity) {
    ctx.textAlign = "center";
    ctx.font = "500 26px Inter, Helvetica, Arial, sans-serif";
    ctx.fillStyle = "#AFC2DE";
    const lines = wrapLines(ctx, activity.trim(), W - 78, 2);
    lines.forEach((line, i) => ctx.fillText(line, W / 2, 180 + i * 32));
  }

  // meta: step + tools, in mono so it reads as machine state
  if (hasMeta) {
    ctx.textAlign = "center";
    ctx.font = "500 19px 'JetBrains Mono', ui-monospace, monospace";
    ctx.fillStyle = "rgba(140, 168, 210, 0.85)";
    ctx.fillText(fitText(ctx, meta, W - 90), W / 2, H - 52);
  }

  return canvas;
}

export default function NamePlate({
  name,
  status = "IDLE",
  activity = null,
  tag = null,
  color = null,
  meta = null,
  y = 2.05,
  scale = 1,
}) {
  const textureRef = useRef(null);

  const texture = useMemo(() => {
    const canvas = drawLabel({ name, tag, color, status, activity, meta });
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    tex.needsUpdate = true;
    return tex;
  }, [name, tag, color, status, activity, meta]);

  const hasActivity = Boolean(activity && activity.trim());
  const hasMeta = Boolean(meta && meta.trim());
  const panelH = hasActivity ? (hasMeta ? 292 : 258) : 196;
  const heightRatio = panelH / PANEL_W;

  useEffect(() => {
    const previous = textureRef.current;
    textureRef.current = texture;
    return () => {
      if (previous && previous !== texture) previous.dispose();
    };
  }, [texture]);

  useEffect(
    () => () => {
      texture.dispose();
    },
    [texture]
  );

  return (
    <Billboard position={[0, y, 0]}>
      <mesh scale={scale}>
        <planeGeometry args={[PLANE_W, PLANE_W * heightRatio]} />
        <meshBasicMaterial map={texture} transparent depthWrite={false} toneMapped={false} />
      </mesh>
    </Billboard>
  );
}

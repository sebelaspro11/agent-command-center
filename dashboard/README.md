# Dashboard — OSINT command centre viewer

Source of the 3D control room: eight robot analysts, a floor, and a live status
feed driven by Hermes agent events. Vendored here so one repository can stand up
the whole stack on a new server. See `../DEPLOY.md` for the install sequence.

## Three pieces

```
Hermes agent  --hooks-->  plugin  --append-->  hermes-events.jsonl
                                                   |
                                          backend (FastAPI)  :8000
                                                   |  /api /ws /health proxied
                                          frontend (Vite)    :5173
```

| Path | What it is |
|---|---|
| `backend/main.py` | FastAPI: parses the JSONL event feed, aggregates agent state, serves `/api/status` and `/ws`, and can launch a `hermes -z` run when tasking is enabled |
| `backend/data/hermes-events.jsonl` | The event feed. Runtime file, never committed |
| `frontend/` | React 19 + three.js (`@react-three/fiber`, `@react-three/drei`). Vite dev server proxies `/api`, `/ws`, `/health` to the backend on loopback |
| `plugin/osint-dashboard/` | Hermes plugin. Maps subagent lifecycle hooks onto the eight robot stations and appends one JSON object per event |
| `MOTION.md` | Floor plan, pose targets, damping constants, and why they are what they are |

## Robot mapping

Eight stations: COMMAND, WEB OSINT, SOCMINT, DARK WEB, VERIFICATION, LINK
ANALYSIS (knowledge graph), ANALYSIS, REPORTING. The plugin decides which robot
gets an event by reading a declared discipline at the front of the child's task
text (`"You are the Verification Specialist. ..."`), because the workspace
`AGENTS.md` requires `role: "leaf"` for every child and puts the discipline in
the task. Events also carry an `activity` string that the frontend renders as
what the agent is doing right now.

A robot that never lights up is almost always one of two things: no child was
delegated to that station, or the plugin and the backend disagree about which
file the feed lives in.

## Build

```bash
python3 -m venv backend/venv
backend/venv/bin/pip install -r backend/requirements.txt
cd frontend && npm ci
```

`../deploy/install.sh` does both, plus installs the plugin.

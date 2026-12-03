
import asyncio
import hmac
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
# Same env var the Hermes plugin honours, so a test run can point both ends at
# a scratch event file instead of the live feed.
EVENT_FILE = Path(
    os.environ.get("OSINT_DASHBOARD_EVENT_FILE")
    or BASE_DIR / "data" / "hermes-events.jsonl"
)

# --------------------------------------------------
# WEB TASKING
# --------------------------------------------------

# The dashboard runs an agent, and an agent spends model tokens. That endpoint
# is therefore OFF unless a token is configured, because the frontend is
# reachable through a public tunnel with no login of its own.
WORKSPACE = Path(os.environ.get("OSINT_WORKSPACE") or "/data/home/osint-intelligence")
TASKING_TOKEN_FILE = Path(
    os.environ.get("OSINT_TASKING_TOKEN_FILE")
    or Path.home() / ".config" / "osint-intelligence" / "tasking.env"
)
LOG_DIR = WORKSPACE / "logs"
CASES_DIR = WORKSPACE / "cases"
TELEGRAM_SENDER = WORKSPACE / "tools" / "telegram-report.py"
MAX_PROMPT = 4000
MAX_CASE = 64
# Same shape run-case.sh enforces for a case directory name.
CASE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RUN_TIMEOUT = int(os.environ.get("OSINT_TASK_TIMEOUT") or 2700)  # 45 minutes
TAIL_LINES = 40

# The gateway hosts the agent turns. `hermes -z` is only a client: the turn
# runs inside the gateway process, which spawns its own tool workers. Killing
# the client therefore leaves the investigation running -- that is why a Stop
# used to leave agents working after the button was pressed.


def _cmdline(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(
            "utf-8", "replace"
        )
    except OSError:
        return ""


def all_pids() -> list[int]:
    try:
        return [int(n) for n in os.listdir("/proc") if n.isdigit()]
    except OSError:
        return []


# Signatures of a live agent turn's workers. Matching the worker directly, rather
# than walking up from the gateway, is deliberate: the gateway's pid file is
# rewritten on every restart and can point at a process that has already gone,
# which made the first version of this stop silently do nothing.
_WORKER_SIGNATURES = (
    "hermes_kernel_runner.py",
    "chrome --remote-debugging",
    "browser_harness",
)
_WORKER_INFRA = (
    "mcp-server-filesystem",
    "process_supervisor.sh",
)


def _is_turn_worker(pid: int) -> bool:
    cmd = _cmdline(pid)
    if not cmd or any(sig in cmd for sig in _WORKER_INFRA):
        return False
    if any(sig in cmd for sig in _WORKER_SIGNATURES):
        return True
    # A tool shell the agent spawned carries the Hermes environment scaffold.
    if "bash -c" in cmd and ("__hermes_" in cmd or "AI_AGENT" in cmd):
        return "__hermes_" in cmd
    return False


def turn_worker_pids() -> set[int]:
    """Every live agent-turn worker on this machine.

    Scanned globally: a worker's parent is the gateway, and the gateway is
    restarted often, so parentage is the one thing that cannot be relied on.
    Infrastructure the gateway also runs (MCP servers, its supervisor) is
    excluded by name.
    """
    return {pid for pid in all_pids() if _is_turn_worker(pid)}


def _alive(pid: int) -> bool:
    return Path(f"/proc/{pid}").exists()


def _ppid_of(pid: int) -> int | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        return int(stat[stat.rindex(")") + 2:].split()[1])
    except (OSError, ValueError, IndexError):
        return None


def gateway_pids() -> list[int]:
    """Parent(s) of the live turn workers -- i.e. the gateway(s) running them.

    Derived from the workers rather than from a cmdline or a pid file: the
    gateway rewrites its argv and its pid file on restart, and matching those
    was what made the first version of Stop miss entirely.
    """
    parents = {_ppid_of(pid) for pid in turn_worker_pids()}
    return sorted(p for p in parents if p and Path(f"/proc/{p}").exists())


async def _run_hermes(*args: str, timeout: float = 60.0) -> dict:
    hermes = shutil.which("hermes") or "/data/home/.local/bin/hermes"
    try:
        proc = await asyncio.create_subprocess_exec(
            hermes, *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return {"ok": proc.returncode == 0, "code": proc.returncode,
                "output": out.decode("utf-8", "replace")[-600:]}
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except Exception:
            pass
        return {"ok": False, "code": None, "output": f"hermes {' '.join(args)} timed out"}
    except OSError as exc:
        return {"ok": False, "code": None, "output": str(exc)}


async def gateway_is_up() -> bool:
    result = await _run_hermes("gateway", "status", timeout=25)
    return "✓ Gateway is running" in result["output"] or "Gateway is running" in result["output"]


async def restart_gateway() -> dict:
    """Stop the gateway (interrupting live turns) and bring it back.

    `hermes gateway stop -y` is the documented way to interrupt live turns, and
    it is the only one: the client detaches rather than cancelling, and the
    turn's workers are respawned while the turn lives. `gateway restart` is not
    used because in a manually-run setup it takes the gateway into the
    foreground and never returns.
    """
    stop = await _run_hermes("gateway", "stop", "-y", timeout=60)

    # Sweep anything the stop left behind before starting a fresh gateway.
    survivors = turn_worker_pids()
    for pid in survivors:
        try:
            os.kill(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    if survivors:
        await asyncio.sleep(1.0)

    hermes = shutil.which("hermes") or "/data/home/.local/bin/hermes"
    try:
        subprocess.Popen(
            [hermes, "gateway", "run", "--quiet", "--idle-exit"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            cwd=str(WORKSPACE),
        )
    except OSError as exc:
        return {"ok": False, "output": f"{stop['output']} | start failed: {exc}"}

    for _ in range(40):
        await asyncio.sleep(0.5)
        if await gateway_is_up():
            return {"ok": stop["ok"], "output": stop["output"]}
    return {"ok": False, "output": f"{stop['output']} | gateway did not come back up"}


def gateway_control_enabled() -> bool:
    """Whether Stop may restart the gateway.

    On by default. Tests set OSINT_GATEWAY_RESTART=0 so a suite can never stop
    the gateway a real investigation is using.
    """
    return (os.environ.get("OSINT_GATEWAY_RESTART", "1").strip().lower()
            not in ("0", "false", "no", "off"))


async def stop_run_workers(baseline: set[int] | None) -> dict:
    """Stop the run for real.

    Killing the `hermes -z` client only detaches it -- Hermes says so itself
    ("Detached; accepted work continues at the gateway") -- and killing the
    turn's tool workers is a losing race, because the gateway respawns them
    while the turn is still live. The only mechanism that ends an in-flight turn
    is a gateway restart, which is what the CLI offers and what this does.

    Verified afterwards, so the result reports what actually happened rather
    than assuming it worked.
    """
    if baseline is None:
        baseline = set()

    if not gateway_control_enabled():
        # Gateway control is switched off (tests). The client is already gone;
        # report honestly that the gateway-side turn was not touched.
        return {
            "signalled": 0,
            "force_killed": 0,
            "gateway_restarted": False,
            "remaining": 0,
            "gateway_control": "disabled",
        }

    before = turn_worker_pids() - baseline
    restart = await restart_gateway()

    # Give the new gateway a moment to finish coming up, then sweep anything
    # left over from the turn that was cut off.
    await asyncio.sleep(2.5)
    survivors = turn_worker_pids() - baseline
    force_killed = 0
    for pid in survivors:
        try:
            os.kill(pid, signal.SIGKILL)
            force_killed += 1
        except (ProcessLookupError, PermissionError):
            pass
    if force_killed:
        await asyncio.sleep(1.0)

    remaining = turn_worker_pids() - baseline

    return {
        "signalled": len(before),
        "force_killed": force_killed,
        "gateway_restarted": bool(restart.get("ok")),
        "remaining": len(remaining),
        "gateway_output": restart.get("output", ""),
    }


def load_tasking_token() -> str:
    """Env first, then the private file. Empty means tasking is disabled."""
    token = (os.environ.get("OSINT_TASKING_TOKEN") or "").strip()
    if token:
        return token
    try:
        for line in TASKING_TOKEN_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == "OSINT_TASKING_TOKEN":
                return value.strip().strip("'\"")
    except OSError:
        return ""
    return ""


class TaskRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=MAX_PROMPT)
    # Optional case id. When given, the run is told to work inside
    # cases/<case_id>/ so a report lands where the sender looks for it.
    case_id: str | None = Field(default=None, max_length=MAX_CASE)


class TelegramRequest(BaseModel):
    case_id: str | None = Field(default=None, max_length=MAX_CASE)
    as_text: bool = False
    dry_run: bool = False


# One run at a time: two Hermes one-shots on the same workspace would fight over
# the event feed and the case directories.
_run: dict = {
    "running": False,
    "prompt": None,
    "case_id": None,
    "started": None,
    "finished": None,
    "exit_code": None,
    "log": None,
    "timed_out": False,
    "error": None,
    "stopped": False,
    "baseline": None,
}
_process: asyncio.subprocess.Process | None = None


def tail(path: Path, lines: int = TAIL_LINES) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return text.splitlines()[-lines:]


def token_ok(supplied: str | None) -> bool:
    """True only when a token is configured and the caller sent it."""
    expected = load_tasking_token()
    return bool(expected and supplied and hmac.compare_digest(supplied, expected))


def tasking_public_state(detailed: bool = False) -> dict:
    """What the UI may see. Never includes the token itself.

    The dashboard is reachable through a public tunnel, so the run *status* is
    public (is anything running?) while the prompt and the log tail — which can
    contain investigation material — need the tasking token.
    """
    state = {
        "enabled": bool(load_tasking_token()),
        "running": _run["running"],
        "started": _run["started"],
        "finished": _run["finished"],
        "exit_code": _run["exit_code"],
        "timed_out": _run["timed_out"],
        "error": _run["error"],
        "stopped": _run["stopped"],
        "timeout_seconds": RUN_TIMEOUT,
        "workspace": str(WORKSPACE),
        "elapsed": int(time.time() - _run["started"])
        if _run["running"] and _run["started"] else 0,
        "detailed": detailed,
        "prompt": "",
        "case_id": _run["case_id"],
        "log": None,
        "log_tail": [],
    }
    if detailed:
        state["prompt"] = (_run["prompt"] or "")[:200]
        state["log"] = _run["log"]
        state["log_tail"] = tail(Path(_run["log"])) if _run["log"] else []
    return state


def require_token(supplied: str | None) -> None:
    expected = load_tasking_token()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail=(
                "Web tasking is disabled. Set OSINT_TASKING_TOKEN, or write it to "
                f"{TASKING_TOKEN_FILE} (chmod 600), then restart the backend."
            ),
        )
    if not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing tasking token.")


def normalize_case(case_id: str | None) -> str | None:
    """Validate a case id and return it, or None when not supplied."""
    if case_id is None:
        return None
    case = case_id.strip()
    if not case:
        return None
    if not CASE_RE.match(case):
        raise HTTPException(
            status_code=422,
            detail=(
                "Case id may contain only letters, digits, dot, dash and underscore, "
                "and must start with a letter or digit."
            ),
        )
    return case


def prepare_case(case: str) -> Path:
    """Create the case skeleton and refuse anything outside cases/."""
    case_dir = (CASES_DIR / case).resolve()
    # CASE_RE already forbids '/' and '..', but resolve again so a symlink
    # cannot escort the write outside the workspace.
    if CASES_DIR.resolve() not in case_dir.parents:
        raise HTTPException(status_code=422, detail=f"case escapes cases/: {case}")
    for sub in ("collection", "analysis", "evidence", "reports"):
        (case_dir / sub).mkdir(parents=True, exist_ok=True)
    return case_dir


def build_prompt(prompt: str, case: str | None) -> str:
    """Build the agent task.

    A case run renders the shared Lead orchestration contract in
    tools/lead-prompt.txt, so a run started from the browser gets exactly the
    discipline boundaries a shell run gets. Without a case there is no report
    to orchestrate, so the prompt is passed through unchanged.

    This used to be an inline prefix that named a discipline ("have the
    Reporting Specialist write ..."). The dashboard classifier reads the front
    of a child's task text, so that prefix made every subagent of the run
    classify as REPORTING and its collection work was drawn on the reporting
    robot. The prompt now names no discipline before the task text.
    """
    if not case:
        return prompt

    renderer = WORKSPACE / "tools" / "lead_prompt.py"
    try:
        result = subprocess.run(
            [sys.executable, str(renderer), "--case", case, "--task", prompt],
            capture_output=True, text=True, timeout=30, cwd=str(WORKSPACE),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise HTTPException(status_code=500, detail=f"prompt renderer failed: {exc}")

    if result.returncode != 0 or not result.stdout.strip():
        detail = (result.stderr or result.stdout or "no output").strip()[:500]
        raise HTTPException(status_code=500, detail=f"prompt renderer failed: {detail}")

    return result.stdout


async def _supervise(proc: asyncio.subprocess.Process, log_path: Path) -> None:
    """Wait for the run, enforce the timeout, and record the outcome."""
    try:
        try:
            await asyncio.wait_for(proc.wait(), timeout=RUN_TIMEOUT)
        except asyncio.TimeoutError:
            _run["timed_out"] = True
            # A timeout must stop the work, not just the client: the turn lives
            # in the gateway, so its workers are signalled as well.
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(os.getpgid(proc.pid), sig)
                except (ProcessLookupError, PermissionError):
                    break
                try:
                    await asyncio.wait_for(proc.wait(), timeout=10)
                    break
                except asyncio.TimeoutError:
                    continue
            await stop_run_workers(_run.get("baseline"))

        # Only a stop or a timeout justifies killing workers. On a clean exit the
        # turn finished on its own, and anything else under the gateway belongs
        # to some other session.
        if _run["stopped"] or _run["timed_out"]:
            await stop_run_workers(_run.get("baseline"))

        _run["exit_code"] = proc.returncode
    except Exception as exc:  # never leave the flag stuck on
        _run["error"] = f"supervisor: {exc}"
    finally:
        _run["running"] = False
        _run["finished"] = time.time()
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(
                f"\n--- finished {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} "
                f"exit={_run['exit_code']} timed_out={_run['timed_out']} "
                f"stopped={_run['stopped']} ---\n"
            )
        global _process
        _process = None


AGENT_IDS = [
    "COMMAND",
    "SOCMINT",
    "DARK WEB",
    "COLLECTION",
    "VERIFICATION",
    "ANALYSIS",
    "KNOWLEDGE GRAPH",
    "REPORTING",
]

agent_states = {
    agent_id: {
        "agent_id": agent_id,
        "status": "IDLE",
        "activity": None,
        "last_event": None,
        "last_updated": None,
        "iteration": None,
        "tool_names": [],
    }
    for agent_id in AGENT_IDS
}

connections: set[WebSocket] = set()


def apply_event(event: dict):
    agent_id = event.get("agent_id")
    status = event.get("status")

    if agent_id not in agent_states:
        return

    if status not in {"IDLE", "WORKING", "THINKING"}:
        return

    update = {
        "status": status,
        "last_event": event.get("event"),
        "last_updated": event.get("timestamp"),
    }

    # "activity" is a one-line description of what the agent is doing now.
    # Absent means "unchanged"; an explicit null means "nothing to report".
    if "activity" in event:
        update["activity"] = event.get("activity")

    # The step number and tool list let the dashboard describe the current
    # action instead of only its state. Tool events carry tool_names but a null
    # iteration, so keep the last known step rather than blanking it.
    if isinstance(event.get("iteration"), int):
        update["iteration"] = event["iteration"]

    tool_names = event.get("tool_names")
    if isinstance(tool_names, list):
        update["tool_names"] = tool_names

    agent_states[agent_id].update(update)


async def broadcast(payload: dict):
    disconnected = []

    for websocket in list(connections):
        try:
            await websocket.send_json(payload)
        except Exception:
            disconnected.append(websocket)

    for websocket in disconnected:
        connections.discard(websocket)


async def event_reader():
    """
    Follow the Hermes JSONL event file.
    Existing events are loaded once, then new events are streamed.
    """

    EVENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    EVENT_FILE.touch(exist_ok=True)

    with EVENT_FILE.open("r", encoding="utf-8") as file:
        # Reconstruct latest states from existing events.
        for line in file:
            try:
                apply_event(json.loads(line))
            except (json.JSONDecodeError, TypeError):
                continue

        # Follow new events.
        while True:
            try:
                if EVENT_FILE.stat().st_size < file.tell():
                    file.seek(0)
            except FileNotFoundError:
                EVENT_FILE.touch(exist_ok=True)
                file.seek(0)

            line = file.readline()

            if not line:
                await asyncio.sleep(0.2)
                continue

            try:
                event = json.loads(line)
                apply_event(event)

                await broadcast({
                    "type": "event",
                    "event": event,
                    "agents": agent_states,
                })

            except (json.JSONDecodeError, TypeError):
                continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    reader_task = asyncio.create_task(event_reader())
    yield
    reader_task.cancel()

    try:
        await reader_task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="OSINT Hermes Integration",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    return {
        "status": "online",
        "service": "OSINT Hermes Integration",
    }


@app.get("/api/status")
async def get_status():
    return {
        "gateway": "event-feed",
        "agents": agent_states,
    }


@app.get("/api/tasking")
async def tasking_state(
    x_tasking_token: str | None = Header(default=None, alias="X-Tasking-Token"),
):
    """Current run state. Status is public; prompt and log need the token."""
    return tasking_public_state(detailed=token_ok(x_tasking_token))


@app.post("/api/tasking")
async def start_tasking(
    request: TaskRequest,
    x_tasking_token: str | None = Header(default=None, alias="X-Tasking-Token"),
):
    """Run `hermes -z <prompt>` in the workspace and stream its state back.

    Blocking risks, and how they are handled: no token configured means the
    endpoint is off (503); a wrong token is refused (401); a second run while
    one is active is refused (409); a run that exceeds OSINT_TASK_TIMEOUT is
    stopped with its whole process tree.
    """
    require_token(x_tasking_token)

    prompt = request.prompt.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="Prompt is empty.")

    case = normalize_case(request.case_id)
    if case:
        prepare_case(case)

    if _run["running"]:
        raise HTTPException(
            status_code=409,
            detail="A run is already active. Cancel it or wait for it to finish.",
        )

    hermes = shutil.which("hermes") or "/data/home/.local/bin/hermes"
    if not Path(hermes).is_file():
        raise HTTPException(status_code=500, detail=f"hermes not found at {hermes}")

    # Render the task before anything is created on disk, so a failure here
    # leaves no half-started run behind.
    agent_prompt = build_prompt(prompt, case)

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    log_path = LOG_DIR / f"web-task-{stamp}.log"
    usage_path = LOG_DIR / f"web-task-{stamp}.usage.json"

    header = (
        f"# web tasking {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}\n"
        f"# cwd    : {WORKSPACE}\n"
        f"# case   : {case or '(none)'}\n"
        f"# prompt : {prompt}\n"
        f"# usage  : {usage_path}\n\n"
    )

    log_handle = log_path.open("w", encoding="utf-8")
    log_handle.write(header)
    log_handle.flush()

    env = {**os.environ, "HERMES_ACCEPT_HOOKS": "1"}

    global _process
    # Snapshot live turn workers BEFORE spawning. Normally empty, but taking it
    # means a pre-existing turn is never mistaken for this run's.
    baseline = turn_worker_pids()

    try:
        _process = await asyncio.create_subprocess_exec(
            hermes, "-z", agent_prompt,
            "--usage-file", str(usage_path),
            cwd=str(WORKSPACE),
            stdout=log_handle,
            stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL,
            env=env,
            start_new_session=True,  # own process group, so cancel hits children
        )
    except OSError as exc:
        log_handle.close()
        raise HTTPException(status_code=500, detail=f"could not start hermes: {exc}")
    finally:
        log_handle.close()

    _run.update({
        "running": True,
        "prompt": prompt,
        "case_id": case,
        "started": time.time(),
        "finished": None,
        "exit_code": None,
        "log": str(log_path),
        "timed_out": False,
        "error": None,
        "stopped": False,
        "baseline": baseline,
    })

    asyncio.create_task(_supervise(_process, log_path))

    return {
        "started": True,
        "pid": _process.pid,
        "log": str(log_path),
        "state": tasking_public_state(detailed=True),
    }


@app.post("/api/tasking/cancel")
async def cancel_tasking(
    x_tasking_token: str | None = Header(default=None, alias="X-Tasking-Token"),
):
    """Stop the run — client and gateway workers both.

    Killing `hermes -z` alone stops nothing: it is a client, and the turn keeps
    running inside the gateway, which is why the floor carried on investigating
    after Stop. This signals the client's process group AND every process the
    gateway gained since the run started, so the tool shells and kernels the
    turn is using are terminated too.
    """
    require_token(x_tasking_token)

    if not _run["running"]:
        raise HTTPException(status_code=409, detail="No run is active.")

    _run["stopped"] = True
    client_pid = _process.pid if _process is not None else None

    if client_pid is not None:
        try:
            os.killpg(os.getpgid(client_pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            pass

    workers = await stop_run_workers(_run.get("baseline"))

    return {
        "stopping": True,
        "pid": client_pid,
        "workers": workers,
    }


@app.get("/api/telegram")
async def telegram_status(
    x_tasking_token: str | None = Header(default=None, alias="X-Tasking-Token"),
):
    """Whether Telegram delivery is configured, and for which channel.

    The channel name is not a secret but the token is, so this reports only
    whether a token and chat id are present.
    """
    config = Path.home() / ".config" / "osint-intelligence" / "telegram.env"
    token_set = bool((os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip())
    chat_set = bool((os.environ.get("TELEGRAM_CHAT_ID") or "").strip())
    source = "environment" if (token_set or chat_set) else None

    if config.is_file():
        try:
            for line in config.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                value = value.strip().strip("'\"")
                if key.strip() == "TELEGRAM_BOT_TOKEN" and value and "PASTE" not in value:
                    token_set = True
                if key.strip() == "TELEGRAM_CHAT_ID" and value and "PASTE" not in value:
                    chat_set = True
                source = source or "config file"
        except OSError:
            pass

    return {
        "configured": token_set and chat_set,
        "token_set": token_set,
        "chat_set": chat_set,
        "source": source,
        "config": str(config),
        "sender_present": TELEGRAM_SENDER.is_file(),
        "detailed": token_ok(x_tasking_token),
    }


@app.post("/api/telegram")
async def send_to_telegram(
    request: TelegramRequest,
    x_tasking_token: str | None = Header(default=None, alias="X-Tasking-Token"),
):
    """Send a case report to the configured Telegram channel.

    Shells out to tools/telegram-report.py, which owns the Bot API details, the
    config file and the redaction of the token. Only a fixed argv is built and
    no shell is involved, so a case id cannot become a command.
    """
    require_token(x_tasking_token)

    if not TELEGRAM_SENDER.is_file():
        raise HTTPException(
            status_code=500, detail=f"sender not found at {TELEGRAM_SENDER}"
        )

    case = normalize_case(request.case_id) or _run["case_id"]

    argv = [sys.executable, str(TELEGRAM_SENDER)]
    if case:
        argv += ["--case", case]
    if request.as_text:
        argv += ["--as-text"]
    if request.dry_run:
        argv += ["--dry-run"]

    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            cwd=str(WORKSPACE),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            stdin=asyncio.subprocess.DEVNULL,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=180)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="Telegram send timed out after 3 minutes.")
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"could not run sender: {exc}")

    out = stdout.decode("utf-8", "replace").strip()
    err = stderr.decode("utf-8", "replace").strip()

    if proc.returncode != 0:
        raise HTTPException(
            status_code=502,
            detail=(err or out or f"sender exited {proc.returncode}")[:1500],
        )

    return {
        "sent": not request.dry_run,
        "case": case,
        "output": out,
        "warnings": err,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connections.add(websocket)

    try:
        await websocket.send_json({
            "type": "snapshot",
            "agents": agent_states,
        })

        while True:
            # Keep the connection alive.
            await websocket.receive_text()

    except WebSocketDisconnect:
        pass
    finally:
        connections.discard(websocket)

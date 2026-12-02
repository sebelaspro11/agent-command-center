"""Hermes plugin that streams COMMAND and specialist subagent states to the OSINT 3D dashboard."""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_EVENT_FILE = Path(
    "/data/home/osint-intelligence-dashboard/backend/data/hermes-events.jsonl"
)

_WRITE_LOCK = threading.Lock()
_STATE_LOCK = threading.Lock()

# Sentinel: "leave the agent's current activity string alone".
_KEEP = object()

# Track active sessions so subagent turns never overwrite COMMAND's status
# and parallel subagents on the same department stay active until all finish.
_CHILD_SESSIONS: dict[str, str] = {}
_COMMAND_SESSIONS: set[str] = set()
_ACTIVE_AGENT_CHILDREN: dict[str, set[str]] = {}

# Oneshot delegations (`hermes -z`) spawn the child as a SEPARATE oneshot
# session with parent_session_id = None. Without the lookups below such a child
# is indistinguishable from the Lead, and every one of its tool calls is drawn
# on the COMMAND robot. These caches hold the per-session resolution so at most
# a couple of read-only queries are made per session.
_SESSION_AGENT: dict[str, Optional[str]] = {}
_SESSION_TEXT: dict[str, str] = {}
_SESSION_ATTEMPTS: dict[str, int] = {}
_MAX_LOOKUPS = 4

# Every session ever seen as a child, including ones already stopped. Used so a
# child's own session end is never mistaken for the Lead's and cannot force
# COMMAND to IDLE mid-run.
_KNOWN_CHILD_SESSIONS: set[str] = set()

# Only a DECLARED discipline promotes a parentless session to a specialist. A
# bare request such as "investigate the malaysia leak data in clearnet and dark
# web" keyword-matches DARK WEB but is the Lead's own tasking, so the keyword
# table must not be used here.

# Pass 1 -- an explicitly declared discipline. Hermes always passes
# role="leaf" (see the workspace AGENTS.md), so the discipline name lives in
# the TASK TEXT as "You are the Verification Specialist.", not in the role.
# These patterns therefore run against role + the head of the goal, and they
# require the "<discipline> specialist|analyst|agent" shape so that an
# incidental mention of a discipline later in the task cannot claim it.
# Order matters: KNOWLEDGE GRAPH precedes ANALYSIS because "Link Analysis
# Specialist" ends in the word "Analysis".
_ROLE_MATCH: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("KNOWLEDGE GRAPH", re.compile(r"\b(knowledge[\s_-]*graph|link[\s_-]*analysis)\s+(specialist|analyst|agent)\b", re.I)),
    ("VERIFICATION", re.compile(r"\b(verification|verifier)\s+(specialist|analyst|agent)\b", re.I)),
    ("REPORTING", re.compile(r"\b(reporting)\s+(specialist|analyst|agent)\b", re.I)),
    ("SOCMINT", re.compile(r"\b(socmint)\s+(specialist|analyst|agent)\b", re.I)),
    ("DARK WEB", re.compile(r"\b(dark[\s_-]*web|darkweb)\s+(specialist|analyst|agent)\b", re.I)),
    ("COLLECTION", re.compile(r"\b(web[\s_-]*osint|collection)\s+(specialist|analyst|agent)\b", re.I)),
    ("ANALYSIS", re.compile(r"\b(intelligence[\s_-]*analysis|analysis)\s+(specialist|analyst|agent)\b", re.I)),
)

# Where in role+goal to look for an explicit declaration. The declaration is
# always at the front of the task text; scanning the whole goal lets a late
# "hand the findings to the reporting specialist" hijack the match.
_DECLARATION_WINDOW = 240

# Optional label and "You are the ..." preamble before the declared discipline.
# Hermes prefixes a delegated child's task with "CONTEXT: ", so the anchor has to
# step over that label before it can see the declaration. Without this the
# declaration is never found and every child falls through to the keyword table,
# where a Dark Web child that writes to a collection/ path classifies COLLECTION.
_DECL_PREAMBLE = re.compile(
    r"^[\s\"'`]*"
    r"(?:(?:context|task|goal|instruction|prompt)\s*:\s*)?"
    r"(?:you\s+are\s+(?:the\s+|an?\s+)?)?",
    re.I,
)

# Pass 2 -- fallback keyword table, used only when no discipline is declared.
# COLLECTION is tested before DARK WEB because goal wording for a ransomware
# case routinely contains "ransomware", "leak site" or "threat actor" -- terms
# that belong to the Dark Web pattern but do not make a Web OSINT child a Dark
# Web child.
_ROLE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("SOCMINT", re.compile(r"\b(socmint|social[\s_-]*media|hashtag|discourse|narrative)\b", re.I)),
    ("COLLECTION", re.compile(r"\b(collection|web[\s_-]*osint|osint[\s_-]*collection|seed[\s_-]*sources|collector)\b", re.I)),
    ("DARK WEB", re.compile(r"\b(dark[\s_-]*web|darkweb|tor|onion|extortion|ransomware|leak[\s_-]*site|threat[\s_-]*actor|cyber[\s_-]*threat)\b", re.I)),
    ("VERIFICATION", re.compile(r"\b(verification|verify|verif|fact[\s_-]*check|corroborat|credibility|reliability)\b", re.I)),
    ("KNOWLEDGE GRAPH", re.compile(r"\b(knowledge[\s_-]*graph|link[\s_-]*analysis|entity[\s_-]*link|graph)\b", re.I)),
    ("REPORTING", re.compile(r"\b(reporting|report|executive[\s_-]*summary|consolidat)\b", re.I)),
    ("ANALYSIS", re.compile(r"\b(analysis|analyst|assess|timeline)\b", re.I)),
)

# Human-readable activity for the dashboard. The dashboard shows this as the
# "what is this agent doing right now" line, so it must read as an action
# phrase, not a tool name.
_TOOL_ACTIVITY: dict[str, str] = {
    "read_file": "Reading source files",
    "read_file_batch": "Reading source files",
    "write_file": "Writing findings to disk",
    "patch": "Editing case files",
    "apply_patch": "Editing case files",
    "execute_code": "Running analysis code",
    "terminal": "Running shell commands",
    "web_search": "Searching public sources",
    "search_files": "Searching the workspace",
    "delegate_task": "Delegating to specialists",
}

# Leading scaffolding to strip before showing a task as a description:
#   "You are the Verification Specialist. Read skills/verification/SKILL.md, then ..."
_BOILERPLATE = (
    re.compile(r"^\s*you are (?:the|a|an)\s+[^.]{0,80}?\.\s*", re.I),
    # The path rule must come first: it contains a dot (".md"), so a naive
    # "read up to the first full stop" rule stops mid-filename and leaves
    # "Md, then grade ..." behind.
    re.compile(r"^\s*read\s+[^.]{0,160}?\.md\b[,;:]?\s*(?:then\s+)?", re.I),
    re.compile(r"^\s*read\s+(?:your\s+)?(?:skill|skills)\b[^.]{0,140}?\.\s*(?:then\s*)?", re.I),
    # Delegation constraints a Lead prepends to the child's brief. They are
    # instructions to the child, not a description of the work.
    re.compile(r"^\s*(?:do not|don't)\b[^.]*\.\s*", re.I),
    re.compile(r"^\s*your (?:sole |only )?(?:job|task) is (?:to\s+)?", re.I),
)


def _event_file() -> Path:
    raw = os.environ.get("OSINT_DASHBOARD_EVENT_FILE")
    return Path(raw) if raw else DEFAULT_EVENT_FILE


def _state_db() -> Optional[Path]:
    """Hermes session/message store, where a oneshot child's task text lives."""
    raw = os.environ.get("HERMES_STATE_DB")
    path = Path(raw) if raw else Path.home() / ".hermes" / "state.db"
    return path if path.exists() else None


def _anchored_declaration(text: str) -> Optional[str]:
    """A discipline DECLARED at the front of the text, else None.

    Hermes writes the declaration at the start of a child's task:
    "You are the Verification Specialist. Read skills/verification/SKILL.md ...".
    Matching anywhere in the first _DECLARATION_WINDOW characters is not good
    enough: a Lead-side instruction such as "have the Reporting Specialist write
    the report" sitting in a task preamble would claim REPORTING for a child
    that then does collection work, and the dashboard would draw that work on
    the reporting robot. Only the front of the text declares a discipline.
    """
    head = (text or "").strip()[:_DECLARATION_WINDOW]
    preamble = _DECL_PREAMBLE.match(head)
    start = preamble.end() if preamble else 0
    for agent_id, pattern in _ROLE_MATCH:
        if pattern.match(head, start):
            return agent_id
    return None


def _declared_discipline(text: str) -> Optional[str]:
    """Return a discipline only when the text DECLARES one (pass 1 only)."""
    return _anchored_declaration(text)


def _first_user_message(session_id: str) -> str:
    """First user message of a session, read-only and failure-tolerant."""
    db_path = _state_db()
    if not session_id or db_path is None:
        return ""
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=0.25)
        try:
            conn.execute("PRAGMA busy_timeout = 200")
            row = conn.execute(
                "SELECT content FROM messages "
                "WHERE session_id = ? AND role = 'user' ORDER BY id LIMIT 1",
                (session_id,),
            ).fetchone()
        finally:
            conn.close()
    except Exception:
        # Telemetry must never interrupt Hermes execution.
        return ""
    return str(row[0]) if row and row[0] else ""


def _resolve_session(session_id: str) -> tuple[Optional[str], str]:
    """(discipline, task text) for a session, or (None, text) when it is a Lead.

    A missing message row is NOT cached: the user message may not be written
    yet at the first hook call, so the lookup is retried a few times before the
    session is settled as a Lead.
    """
    if session_id in _SESSION_AGENT:
        return _SESSION_AGENT[session_id], _SESSION_TEXT.get(session_id, "")
    if _SESSION_ATTEMPTS.get(session_id, 0) >= _MAX_LOOKUPS:
        return None, _SESSION_TEXT.get(session_id, "")
    _SESSION_ATTEMPTS[session_id] = _SESSION_ATTEMPTS.get(session_id, 0) + 1

    text = _first_user_message(session_id)
    if not text:
        return None, ""

    agent_id = _declared_discipline(text)
    _SESSION_AGENT[session_id] = agent_id
    _SESSION_TEXT[session_id] = text
    return agent_id, text


def _adopt_child(session_id: str, agent_id: str, task: str) -> None:
    """Register a oneshot child so its tool calls land on the right robot."""
    with _STATE_LOCK:
        if session_id in _CHILD_SESSIONS:
            return
        _CHILD_SESSIONS[session_id] = agent_id
        _KNOWN_CHILD_SESSIONS.add(session_id)
        _ACTIVE_AGENT_CHILDREN.setdefault(agent_id, set()).add(session_id)
        _COMMAND_SESSIONS.discard(session_id)
    _emit(
        "subagent:start",
        agent_id,
        "WORKING",
        session_id=session_id,
        activity=_short_task(task) or f"{agent_id.title()} engaged",
    )


def _forget_session(session_id: str) -> None:
    _SESSION_AGENT.pop(session_id, None)
    _SESSION_TEXT.pop(session_id, None)
    _SESSION_ATTEMPTS.pop(session_id, None)


def _classify_agent(role: str, goal: str) -> str:
    """Map a subagent role/goal string to one of the 7 specialist dashboard IDs.

    Three passes, in decreasing authority:

    1. a discipline declared at the FRONT of the task text ("You are the
       Verification Specialist.") -- this is the shape Hermes actually sends;
    2. a discipline in the legacy `role` field, for older callers;
    3. the ordered keyword table, for a child that declared nothing.

    Pass 1 is anchored, not a substring scan: a task preamble that merely
    mentions "have the Reporting Specialist write the report" must not claim
    REPORTING for a child that then does collection work.
    """
    role_text = (role or "").strip()

    declared = _anchored_declaration(goal) or _anchored_declaration(role_text)
    if declared:
        return declared

    text = f"{role_text} {goal or ''}".strip()
    for agent_id, pattern in _ROLE_RULES:
        if pattern.search(text):
            return agent_id
    return "ANALYSIS"


def _tool_activity(tool_name: str) -> str:
    if not tool_name:
        return "Working"
    return _TOOL_ACTIVITY.get(tool_name) or f"Using {tool_name}"


def _short_task(goal: str, limit: int = 96) -> str:
    """Turn a full delegation prompt into one short description line."""
    text = " ".join((goal or "").split())
    for _ in range(8):
        before = text
        for pattern in _BOILERPLATE:
            text = pattern.sub("", text)
        if text == before:
            break

    text = text.lstrip(" ,;:-")
    if not text:
        return ""

    # A one-line description: the first sentence, when it stands on its own.
    # "Write the consolidated report. Read, in /data/..." -> the first part.
    parts = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)
    if len(parts) > 1 and 20 <= len(parts[0]) <= limit:
        text = parts[0]

    text = text[0].upper() + text[1:]
    if len(text) > limit:
        cut = text[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-")
        text = (cut or text[:limit]) + "…"
    return text


def _emit(
    event_name: str,
    agent_id: str,
    status: str,
    *,
    platform: Optional[str] = None,
    session_id: Optional[str] = None,
    tool_names: Optional[list[str]] = None,
    activity: Any = _KEEP,
) -> None:
    event_file = _event_file()
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event_name,
        "agent_id": agent_id,
        "status": status,
        "platform": platform or "local",
        "session_id": session_id,
        "iteration": None,
        "tool_names": tool_names or [],
    }
    # Only present when this event changes what the agent is doing. An explicit
    # None clears the line; omission means "unchanged".
    if activity is not _KEEP:
        entry["activity"] = activity

    line = json.dumps(entry, ensure_ascii=False) + "\n"
    try:
        with _WRITE_LOCK:
            event_file.parent.mkdir(parents=True, exist_ok=True)
            with event_file.open("a", encoding="utf-8") as fh:
                fh.write(line)
    except Exception:
        # Telemetry must never interrupt Hermes execution.
        pass


def _on_pre_llm_call(
    session_id: str = "",
    parent_session_id: str = "",
    platform: str = "",
    **_: Any,
) -> None:
    if parent_session_id:
        return
    with _STATE_LOCK:
        if session_id in _CHILD_SESSIONS:
            return

    # A parentless session may still be a delegated child (oneshot mode). Only
    # a declared discipline promotes it; anything else stays on COMMAND.
    if session_id:
        agent_id, task = _resolve_session(session_id)
        if agent_id:
            _adopt_child(session_id, agent_id, task)
            return

    with _STATE_LOCK:
        if session_id:
            _COMMAND_SESSIONS.add(session_id)
    _emit(
        "agent:start",
        "COMMAND",
        "THINKING",
        platform=platform,
        session_id=session_id or None,
        activity="Reviewing findings and planning the next step",
    )


def _on_post_llm_call(
    session_id: str = "",
    platform: str = "",
    **_: Any,
) -> None:
    with _STATE_LOCK:
        if session_id in _CHILD_SESSIONS:
            return
        if session_id and session_id not in _COMMAND_SESSIONS:
            return
    _emit(
        "agent:end",
        "COMMAND",
        "IDLE",
        platform=platform,
        session_id=session_id or None,
        activity=None,
    )


def _on_pre_tool_call(
    tool_name: str = "",
    session_id: str = "",
    parent_session_id: str = "",
    **_: Any,
) -> None:
    with _STATE_LOCK:
        if session_id and session_id in _CHILD_SESSIONS:
            agent_id = _CHILD_SESSIONS[session_id]
        elif not parent_session_id:
            agent_id = None
        else:
            return

    # Late adoption: the session may only be resolvable once its first user
    # message is on disk, which is guaranteed by the time a tool call fires.
    if agent_id is None:
        agent_id = "COMMAND"
        if session_id:
            resolved, task = _resolve_session(session_id)
            if resolved:
                _adopt_child(session_id, resolved, task)
                agent_id = resolved
            else:
                with _STATE_LOCK:
                    _COMMAND_SESSIONS.add(session_id)

    _emit(
        "tool:start",
        agent_id,
        "WORKING",
        session_id=session_id or None,
        tool_names=[tool_name] if tool_name else [],
        activity=_tool_activity(tool_name),
    )


def _on_post_tool_call(
    tool_name: str = "",
    session_id: str = "",
    parent_session_id: str = "",
    **_: Any,
) -> None:
    with _STATE_LOCK:
        if session_id and session_id in _CHILD_SESSIONS:
            # Keep specialist WORKING until subagent_stop completes.
            return
        if parent_session_id or (session_id and session_id not in _COMMAND_SESSIONS):
            return
    _emit(
        "tool:end",
        "COMMAND",
        "THINKING",
        session_id=session_id or None,
        tool_names=[tool_name] if tool_name else [],
    )


def _on_subagent_start(
    parent_session_id: str = "",
    child_session_id: Optional[str] = None,
    child_role: Optional[str] = None,
    child_goal: Optional[str] = None,
    **_: Any,
) -> None:
    agent_id = _classify_agent(child_role or "", child_goal or "")
    key = child_session_id or f"anon-{agent_id}"
    with _STATE_LOCK:
        _CHILD_SESSIONS[key] = agent_id
        if child_session_id:
            _KNOWN_CHILD_SESSIONS.add(child_session_id)
        _ACTIVE_AGENT_CHILDREN.setdefault(agent_id, set()).add(key)
    task = _short_task(child_goal or "")
    _emit(
        "subagent:start",
        agent_id,
        "WORKING",
        session_id=child_session_id or parent_session_id or None,
        activity=task or f"{agent_id.title()} engaged",
    )


def _on_subagent_stop(
    parent_session_id: str = "",
    child_session_id: Optional[str] = None,
    child_role: Optional[str] = None,
    **_: Any,
) -> None:
    with _STATE_LOCK:
        agent_id = _CHILD_SESSIONS.pop(child_session_id, None) if child_session_id else None
        if agent_id is None:
            agent_id = _classify_agent(child_role or "", "")
        active = _ACTIVE_AGENT_CHILDREN.get(agent_id)
        if active is not None:
            if child_session_id:
                active.discard(child_session_id)
            else:
                active.discard(f"anon-{agent_id}")
            still_running = bool(active)
        else:
            still_running = False
    if not still_running:
        _emit(
            "subagent:stop",
            agent_id,
            "IDLE",
            session_id=child_session_id or parent_session_id or None,
            activity=None,
        )


def _on_session_end(session_id: str = "", **_: Any) -> None:
    adopted: Optional[str] = None
    still_running = False
    with _STATE_LOCK:
        known_child = session_id in _KNOWN_CHILD_SESSIONS
        if session_id in _CHILD_SESSIONS:
            adopted = _CHILD_SESSIONS.pop(session_id)
            active = _ACTIVE_AGENT_CHILDREN.get(adopted)
            if active is not None:
                active.discard(session_id)
                still_running = bool(active)
        elif not known_child:
            _COMMAND_SESSIONS.discard(session_id)
        _KNOWN_CHILD_SESSIONS.discard(session_id)

    _forget_session(session_id)

    # A child's session is never the Lead's. A oneshot child ends with its
    # session, so its stop is emitted here — subagent_stop never fires for it.
    # A real subagent has already been stopped by that hook, so nothing is sent.
    if known_child:
        if adopted and not still_running:
            _emit(
                "subagent:stop",
                adopted,
                "IDLE",
                session_id=session_id or None,
                activity=None,
            )
        return

    _emit("session:end", "COMMAND", "IDLE", session_id=session_id or None, activity=None)


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", _on_pre_llm_call)
    ctx.register_hook("post_llm_call", _on_post_llm_call)
    ctx.register_hook("pre_tool_call", _on_pre_tool_call)
    ctx.register_hook("post_tool_call", _on_post_tool_call)
    ctx.register_hook("subagent_start", _on_subagent_start)
    ctx.register_hook("subagent_stop", _on_subagent_stop)
    ctx.register_hook("on_session_end", _on_session_end)

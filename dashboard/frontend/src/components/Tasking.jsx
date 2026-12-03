import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Tasking console.
 *
 * Runs `hermes -z "<prompt>"` on the machine that hosts this dashboard. That is
 * a real agent run that spends model tokens, so the panel states it plainly, and
 * the backend refuses the request unless a tasking token is configured and sent.
 * The token is kept in localStorage after the first use; it is never rendered
 * back into the page.
 */

const TOKEN_KEY = "osint.tasking.token";
const CASE_KEY = "osint.tasking.case";

const IDLE_POLL_MS = 10000;
const ACTIVE_POLL_MS = 2500;

const PLACEHOLDER =
  "investigate malaysia company victim of cyberattack in 2026";

function fmtElapsed(seconds) {
  if (!Number.isFinite(seconds) || seconds <= 0) return "0s";
  const m = Math.floor(seconds / 60);
  const s = seconds % 60;
  return m > 0 ? `${m}m ${s}s` : `${s}s`;
}

export default function Tasking() {
  const [open, setOpen] = useState(() => {
    if (typeof window === "undefined") return false;
    return new URLSearchParams(window.location.search).get("tasking") === "1";
  });
  const [prompt, setPrompt] = useState("");
  const [caseId, setCaseId] = useState(() => {
    try {
      return window.localStorage.getItem(CASE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [telegram, setTelegram] = useState(null);
  const [sendState, setSendState] = useState(null);
  const [token, setToken] = useState(() => {
    try {
      return window.localStorage.getItem(TOKEN_KEY) || "";
    } catch {
      return "";
    }
  });
  const [state, setState] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const pollRef = useRef(null);

  const running = Boolean(state && state.running);

  const fetchState = useCallback(async () => {
    try {
      const response = await fetch("/api/tasking", {
        cache: "no-store",
        // The backend returns status to anyone and the prompt/log only to a
        // caller that proves it holds the tasking token.
        headers: token ? { "X-Tasking-Token": token } : undefined,
      });
      if (!response.ok) return;
      const payload = await response.json();
      setState(payload);
      // Adopt the running case so a send after the run targets the right one.
      if (payload.case_id) setCaseId((current) => current || payload.case_id);
    } catch {
      /* the WS reconnect banner already reports a dead backend */
    }
  }, [token]);

  const fetchTelegram = useCallback(async () => {
    try {
      const response = await fetch("/api/telegram", {
        cache: "no-store",
        headers: token ? { "X-Tasking-Token": token } : undefined,
      });
      if (!response.ok) return;
      setTelegram(await response.json());
    } catch {
      /* ignore: the send button reports its own failure */
    }
  }, [token]);

  useEffect(() => {
    fetchState();
    fetchTelegram();
  }, [fetchState, fetchTelegram]);

  // Poll faster while a run is active so the console reads as live.
  useEffect(() => {
    const every = running ? ACTIVE_POLL_MS : IDLE_POLL_MS;
    pollRef.current = setInterval(fetchState, every);
    return () => clearInterval(pollRef.current);
  }, [running, fetchState]);

  const rememberToken = (value) => {
    setToken(value);
    try {
      if (value) window.localStorage.setItem(TOKEN_KEY, value);
      else window.localStorage.removeItem(TOKEN_KEY);
    } catch {
      /* private browsing: keep it in memory only */
    }
  };

  const rememberCase = (value) => {
    setCaseId(value);
    try {
      if (value) window.localStorage.setItem(CASE_KEY, value);
      else window.localStorage.removeItem(CASE_KEY);
    } catch {
      /* private browsing: keep it in memory only */
    }
  };

  const submit = async () => {
    const text = prompt.trim();
    if (!text || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);

    try {
      const response = await fetch("/api/tasking", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tasking-Token": token,
        },
        body: JSON.stringify({
          prompt: text,
          case_id: caseId.trim() || null,
        }),
      });
      const payload = await response.json().catch(() => ({}));

      if (response.status === 401) {
        setError("Tasking token missing or wrong. Paste it below, then run again.");
        return;
      }
      if (response.status === 503) {
        setError(payload.detail || "Web tasking is disabled on the backend.");
        return;
      }
      if (response.status === 409) {
        setError(payload.detail || "A run is already active.");
        return;
      }
      if (!response.ok) {
        setError(payload.detail || `Request failed (${response.status}).`);
        return;
      }

      setState(payload.state || null);
      setNotice("Run started. The floor will animate as the agent works.");
      setPrompt("");
    } catch (err) {
      setError(`Could not reach the backend: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const cancel = async () => {
    setBusy(true);
    setError(null);
    setNotice("Stopping the agent…");
    try {
      const response = await fetch("/api/tasking/cancel", {
        method: "POST",
        headers: { "X-Tasking-Token": token },
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        setError(payload.detail || `Stop failed (${response.status}).`);
        return;
      }
      const payload = await response.json().catch(() => ({}));
      const workers = payload.workers || {};
      const stoppedWorkers = workers.signalled ?? 0;
      setNotice(
        stoppedWorkers > 0 || workers.gateway_restarted
          ? `Stopped: ${stoppedWorkers} agent worker${stoppedWorkers === 1 ? "" : "s"} terminated` +
            (workers.gateway_restarted ? ", gateway restarted." : ".")
          : "Stopped."
      );
      fetchState();
    } catch (err) {
      setError(`Could not reach the backend: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  const sendToTelegram = async () => {
    if (busy || running) return;
    const caseForSend = caseId.trim();
    if (!caseForSend) {
      setError("Enter a case id so the sender knows which report to post.");
      return;
    }
    // A send publishes INTERNAL material to a third-party service, so this is
    // confirmed rather than fired on a single click.
    const ok = window.confirm(
      `Send the ${caseForSend} report to the configured Telegram channel?\n\n` +
        "The report is marked INTERNAL with human review required, and a channel " +
        "publishes it outside this machine."
    );
    if (!ok) return;

    setBusy(true);
    setError(null);
    setNotice(null);
    setSendState(null);

    try {
      const response = await fetch("/api/telegram", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Tasking-Token": token,
        },
        body: JSON.stringify({ case_id: caseForSend }),
      });
      const payload = await response.json().catch(() => ({}));

      if (response.status === 401) {
        setError("Tasking token missing or wrong. Paste it below, then send again.");
        return;
      }
      if (!response.ok) {
        setError(payload.detail || `Send failed (${response.status}).`);
        return;
      }

      setSendState({ ok: true, output: payload.output, case: payload.case });
      setNotice(`Sent the ${payload.case || caseForSend} report to Telegram.`);
      fetchTelegram();
    } catch (err) {
      setError(`Could not reach the backend: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <button type="button" className="tasking-pill" onClick={() => setOpen(true)}>
        <span className={`tasking-pip ${running ? "is-live" : ""}`} />
        {running ? `AGENT RUNNING · ${fmtElapsed(state.elapsed)}` : "TASK THE FLOOR"}
      </button>
    );
  }

  const disabled = state && state.enabled === false;
  const exitCode = state && state.exit_code;
  const telegramReady = telegram && telegram.configured;
  const canSend = !busy && !running && Boolean(caseId.trim());

  return (
    <section className="tasking-panel">
      <header className="tasking-head">
        <span className="tasking-title">TASKING CONSOLE</span>
        <span className="tasking-sub">
          runs <code>hermes -z</code> in {state ? state.workspace : "the workspace"} · spends
          model tokens
        </span>
        <button type="button" className="tasking-close" onClick={() => setOpen(false)}>
          ×
        </button>
      </header>

      {disabled && (
        <p className="tasking-warn">
          Tasking is disabled. Set <code>OSINT_TASKING_TOKEN</code> in the backend
          environment, or write it to
          <code> ~/.config/osint-intelligence/tasking.env</code>, then restart the backend.
        </p>
      )}

      <div className="tasking-row is-case">
        <label className="tasking-case-label" htmlFor="tasking-case">
          CASE
        </label>
        <input
          id="tasking-case"
          className="tasking-case"
          type="text"
          placeholder="e.g. MY-CYBERATTACK-2026 (letters, digits, - _ .)"
          value={caseId}
          onChange={(event) => rememberCase(event.target.value)}
          spellCheck={false}
          autoComplete="off"
          disabled={busy || running}
        />
        <button
          type="button"
          className="tasking-btn is-send"
          onClick={sendToTelegram}
          disabled={!canSend}
          title={
            telegramReady
              ? "Send this case's report to the configured Telegram channel"
              : "Telegram delivery is not configured yet"
          }
        >
          {busy ? "…" : "SEND → TG"}
        </button>
      </div>

      <div className="tasking-row">
        <textarea
          className="tasking-input"
          rows={2}
          placeholder={PLACEHOLDER}
          value={prompt}
          onChange={(event) => setPrompt(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.metaKey || event.ctrlKey)) submit();
          }}
          spellCheck={false}
          disabled={busy || running}
        />
        {running ? (
          <button type="button" className="tasking-btn is-danger" onClick={cancel} disabled={busy}>
            {busy ? "STOPPING…" : "STOP"}
          </button>
        ) : (
          <button
            type="button"
            className="tasking-btn"
            onClick={submit}
            disabled={busy || !prompt.trim() || Boolean(disabled)}
          >
            {busy ? "…" : "RUN"}
          </button>
        )}
      </div>

      {telegram && !telegramReady && (
        <p className="tasking-warn">
          Telegram delivery is not configured. Add <code>TELEGRAM_BOT_TOKEN</code> and
          <code> TELEGRAM_CHAT_ID</code> to
          <code> ~/.config/osint-intelligence/telegram.env</code>, then restart the
          backend. The send button stays disabled until then.
        </p>
      )}

      <div className="tasking-row is-token">
        <input
          className="tasking-token"
          type="password"
          placeholder="tasking token (stored in this browser only)"
          value={token}
          onChange={(event) => rememberToken(event.target.value)}
          spellCheck={false}
          autoComplete="off"
        />
      </div>

      {error && <p className="tasking-error">{error}</p>}
      {notice && !error && <p className="tasking-notice">{notice}</p>}

      {state && (running || state.started) && (
        <div className="tasking-status">
          <div className="tasking-meta">
            <span className={`tasking-pip ${running ? "is-live" : ""}`} />
            {running
              ? `RUNNING · ${fmtElapsed(state.elapsed)}`
              : state.stopped
                ? `STOPPED BY YOU · exit ${exitCode ?? "—"}`
                : exitCode === 0
                  ? "FINISHED · exit 0"
                  : `ENDED · exit ${exitCode ?? "—"}`}
            {state.timed_out ? " · timed out" : ""}
            {state.log ? <span className="tasking-log">{state.log.split("/").pop()}</span> : null}
          </div>
          {state.prompt && <p className="tasking-echo">{state.prompt}</p>}
          {state.log_tail && state.log_tail.length > 0 && (
            <pre className="tasking-tail">{state.log_tail.slice(-12).join("\n")}</pre>
          )}
          {!state.detailed && state.started && (
            <p className="tasking-echo">
              Enter the tasking token to see this run&apos;s prompt and output.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

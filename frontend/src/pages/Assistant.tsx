import { FormEvent, useEffect, useRef, useState } from "react";
import { api } from "../api";
import { StatusBadge } from "../components/StatusBadge";
import type { AgentResponse } from "../types";

interface Message {
  role: "user" | "assistant";
  content: string;
  result?: AgentResponse;
}

const EXAMPLES = [
  "I need access to the finance reporting application because I am joining the finance team.",
  "I need write access to the code repository to push my feature branches.",
  "Can I get admin rights in the Finance Reporting app? I'm taking over the month-end close.",
  "I need to view deal values in the CRM for our revenue forecast.",
];

export function Assistant() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function send(e?: FormEvent, text?: string) {
    e?.preventDefault();
    const message = (text ?? input).trim();
    if (!message || busy) return;
    const history = messages.map(({ role, content }) => ({ role, content }));
    setMessages((m) => [...m, { role: "user", content: message }]);
    setInput("");
    setBusy(true);
    try {
      const result = await api.chat(message, history);
      setMessages((m) => [...m, { role: "assistant", content: result.reply, result }]);
    } catch (err) {
      setMessages((m) => [...m, { role: "assistant", content: `Error: ${(err as Error).message}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="assistant">
      <div className="chat">
        {messages.length === 0 && (
          <div className="empty">
            <h2>What access do you need?</h2>
            <p className="muted">
              Describe the application and why you need it. The agent checks the access policy for your department,
              recommends the least-privileged role and sends the request to your manager.
            </p>
            <div className="examples">
              {EXAMPLES.map((ex) => (
                <button key={ex} className="example" onClick={() => send(undefined, ex)}>{ex}</button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`msg msg-${m.role}`}>
            <div className="bubble">{m.content}</div>
            {m.result && <AgentDetails result={m.result} />}
          </div>
        ))}
        {busy && <div className="msg msg-assistant"><div className="bubble typing">Checking policies…</div></div>}
        <div ref={bottom} />
      </div>

      <form className="composer" onSubmit={send}>
        <input
          placeholder="e.g. I need read access to the Cloud Console to check production logs"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={busy}
        />
        <button className="btn btn-primary" disabled={busy || !input.trim()}>Send</button>
      </form>
    </div>
  );
}

function AgentDetails({ result }: { result: AgentResponse }) {
  const { decision, access_request: req } = result;
  return (
    <div className="agent-details">
      {decision && (
        <div className={`decision ${decision.eligible ? "ok" : "denied"}`}>
          <div className="decision-head">
            <strong>{decision.application_name}</strong>
            <span className="muted small">{decision.department} policy</span>
          </div>
          <div className="kv">
            <span>Requested</span><b>{decision.requested_role ?? "not specified"}</b>
            <span>Recommended</span><b>{decision.recommended_role ?? "—"}</b>
            <span>Allowed</span><b>{decision.allowed_roles.join(", ") || "none"}</b>
          </div>
          <ul className="reasons">{decision.reasons.map((r) => <li key={r}>{r}</li>)}</ul>
        </div>
      )}
      {req && (
        <div className="submitted">
          Request #{req.id} · {req.application.name} · <b>{req.recommended_role}</b> <StatusBadge status={req.status} />
        </div>
      )}
      <details className="trace">
        <summary>Agent trace · {result.mode} · {result.tool_calls.length} tool calls</summary>
        {result.tool_calls.map((t, i) => (
          <div key={i} className="tool">
            <code>{t.name}({JSON.stringify(t.arguments)})</code>
            <pre>{JSON.stringify(t.result, null, 2)}</pre>
          </div>
        ))}
      </details>
    </div>
  );
}

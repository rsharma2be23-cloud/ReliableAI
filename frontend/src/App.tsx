import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import AgentSummary from "./components/AgentSummary";
import TracePanel from "./components/TracePanel";
import Reliability from "./components/Reliability";
import {
  AgentApiError,
  hasConfirmedSimulatedRefund,
  safeAssistantMessage,
  sendAgentChat,
  type AgentChatResponse,
} from "./api/agent";
import { AuthApiError, fetchCurrentUser, loginDemo, revokePublicSession, startPublicSession, type AuthenticatedUser } from "./api/auth";
import "./App.css";

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: AgentChatResponse;
  error?: boolean;
};

const publicDemo = import.meta.env.VITE_RELIABLEAI_PUBLIC_DEMO === "true";

const examples = [
  {
    label: "Track an order",
    message: "What is the status of ORD-DEMO-1001?",
    icon: "↗",
  },
  {
    label: "Check refund eligibility",
    message: "Is ORD-DEMO-1001 eligible for a refund?",
    icon: "◇",
  },
  {
    label: "Request a simulated refund",
    message: "Please request a refund for ORD-DEMO-1001",
    icon: "↻",
  },
];

function newMessageId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 9)}`;
}

function welcomeForCustomer(user: AuthenticatedUser): string {
  if (publicDemo) return "Your fictional order is ready. Try a lookup or simulated refund.";
  const firstName = user.username === "demo-beta" ? "Jamie" : "Alex";
  return `Hi ${firstName}. I can help with demo order questions and simulated refunds. What can I look into?`;
}

function outcomeLabel(response: AgentChatResponse, refundConfirmed: boolean): string {
  if (refundConfirmed) return "Simulated refund confirmed";
  if (response.termination_reason !== "completed") return "Stopped safely";
  const statuses = response.execution_trace.map((step) => step.tool_result_status);
  if (statuses.includes("DATABASE_ERROR")) return "Tool failed safely";
  if (statuses.includes("ORDER_NOT_FOUND")) return "No matching demo order";
  if (response.execution_trace.some((step) => step.tool_name === "request_refund")) {
    return "Refund not confirmed";
  }
  if (
    statuses.some((status) =>
      ["ORDER_NOT_DELIVERED", "NOT_REFUND_ELIGIBLE", "IDEMPOTENCY_KEY_CONFLICT"].includes(status ?? ""),
    )
  ) {
    return "Request safely rejected";
  }
  if (response.tool_calls === 0) return "Answered directly";
  return "Tool activity complete";
}

export default function App() {
  const session = useRef(0);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [accessToken, setAccessToken] = useState<string | null>(() => sessionStorage.getItem("reliableai_demo_token"));
  const [currentUser, setCurrentUser] = useState<AuthenticatedUser | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");
  const [username, setUsername] = useState("demo-alpha");
  const [password, setPassword] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [latestResponse, setLatestResponse] = useState<AgentChatResponse | null>(null);
  const [latestRefundConfirmed, setLatestRefundConfirmed] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const savedToken = sessionStorage.getItem("reliableai_demo_token");
    if (!savedToken) {
      setAuthChecking(false);
      return;
    }
    let cancelled = false;
    void fetchCurrentUser(savedToken)
      .then((user) => {
        if (!cancelled) setCurrentUser(user);
      })
      .catch((error) => {
        if (!cancelled) {
          sessionStorage.removeItem("reliableai_demo_token");
          setAccessToken(null);
          setAuthError(error instanceof AuthApiError && error.status === 401
            ? "Your saved demo session expired. Please sign in again."
            : "Unable to verify your session. Please sign in again.");
        }
      })
      .finally(() => {
        if (!cancelled) setAuthChecking(false);
      });
    return () => { cancelled = true; };
  }, []);

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthLoading(true);
    setAuthError("");
    try {
      const result = await (publicDemo ? startPublicSession() : loginDemo(username, password));
      sessionStorage.setItem("reliableai_demo_token", result.access_token);
      setAccessToken(result.access_token);
      session.current++;
      setCurrentUser(result.user);
      setPassword("");
      setMessages([]);
    } catch (error) {
      setAuthError(error instanceof AuthApiError ? error.message : "Could not sign in to the ReliableAI backend.");
    } finally {
      setAuthLoading(false);
    }
  }

  function logout(message = "") {
    session.current++;
    const generation = session.current;
    if (publicDemo && accessToken && !message) {
      void revokePublicSession(accessToken).catch((error) => {
        if (session.current === generation && !(error instanceof AuthApiError && error.status === 401)) {
          setAuthError("This tab signed out. The server could not revoke the session early.");
        }
      });
    }
    setDraft("");
    setIsLoading(false);
    sessionStorage.removeItem("reliableai_demo_token");
    setAccessToken(null);
    setCurrentUser(null);
    setMessages([]);
    setLatestResponse(null);
    setLatestRefundConfirmed(false);
    setAuthError(message);
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ block: "nearest" });
  }, [messages, isLoading]);

  async function submitMessage(text: string) {
    const content = text.trim();
    if (!content || isLoading || !currentUser || !accessToken) return;
    const active = session.current;

    setMessages((current) => [
      ...current,
      { id: newMessageId(), role: "user", content },
    ]);
    setDraft("");
    setIsLoading(true);
    setLatestResponse(null);
    setLatestRefundConfirmed(false);

    try {
      const response = await sendAgentChat({ text: content, accessToken });
      if (active !== session.current) return;
      const refundConfirmed = hasConfirmedSimulatedRefund(response);
      setLatestResponse(response);
      setLatestRefundConfirmed(refundConfirmed);
      setMessages((current) => [
        ...current,
        {
          id: newMessageId(),
          role: "assistant",
          content: safeAssistantMessage(response),
          response,
        },
      ]);
    } catch (error) {
      if (active !== session.current) return;
      if (error instanceof AgentApiError && error.status === 401) {
        logout("Your demo session expired. Please sign in again.");
        return;
      }
      const message =
        error instanceof AgentApiError
          ? error.message
          : "Could not connect to the ReliableAI backend. Check that it is running.";
      setMessages((current) => [
        ...current,
        { id: newMessageId(), role: "assistant", content: message, error: true },
      ]);
    } finally {
      if (active === session.current) setIsLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitMessage(draft);
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submitMessage(draft);
    }
  }

  function clearConversation() {
    setMessages([]);
    setLatestResponse(null);
    setLatestRefundConfirmed(false);
    setDraft("");
  }

  return (
    <div className="app-frame">
      <header className="topbar">
        <a className="brand" href="#main-content" aria-label="ReliableAI support desk home">
          <span className="brand-mark" aria-hidden="true"><BrandMark /></span>
          <span className="brand-name">reliable<span>ai</span></span>
        </a>
        <div className="topbar-center">
          <span className="topbar-section-mark" aria-hidden="true">✳</span>
          <span>Support desk</span>
          <span className="topbar-divider">/</span>
          <span className="topbar-muted">Agent playground</span>
        </div>
        {currentUser ? (
          <div className="authenticated-controls">
            <span className="sandbox-pill"><span /> {publicDemo ? "Demo visitor" : currentUser.username}</span>
            <button className="clear-button" type="button" onClick={() => logout()} aria-label="Log out">Log out</button>
          </div>
        ) : <span className="sandbox-pill"><span /> Sandbox</span>}
      </header>

      <main className={currentUser ? "page-shell" : "page-shell entry"} id="main-content">
        <section className="page-intro" aria-labelledby="page-title">
          <div>
            <div className="intro-kicker"><span /> RELIABLEAI · CUSTOMER SUPPORT</div>
            <h1 id="page-title">Support, made <em>reliable.</em></h1>
            <p>Follow a support request from intent prediction to a verified tool result.</p>
            {!currentUser && <ol className="intro-flow">
              <li><strong>Ask about an order</strong>Use a fictional account to explore delivery or refund questions.</li>
              <li><strong>Inspect the decision</strong>Compare the predicted intent with the tool the agent actually used.</li>
              <li><strong>Check the safeguards</strong>Try another customer’s order or repeat a simulated refund.</li>
            </ol>}
          </div>
          <div className="demo-notice" role="note">
            <span className="notice-icon" aria-hidden="true"><ShieldIcon /></span>
            <span><strong>{publicDemo ? "Public demo · Deterministic agent" : "Private sandbox"}</strong><br />
            Fictional accounts only. All refunds are simulated.{publicDemo && " Use fictional information only."}</span>
          </div>
        </section>

        {currentUser && <div className="demo-context" role="group" aria-label="Authenticated demo customer context">
          <div className="context-copy">
            <span className="context-avatar" aria-hidden="true"><PersonIcon /></span>
            <span><strong>Demo customer</strong><small>Signed in for this session</small></span>
          </div>
          <strong className="authenticated-customer">
            {publicDemo ? "Order " + currentUser.customer_id.replace("CUST-", "ORD-") : currentUser.customer_id}
          </strong>
          <span className="context-auth-label"><LockIcon /> Token verified</span>
        </div>}
        {currentUser && accessToken && <Reliability token={accessToken} logout={logout} />}

        {authChecking ? (
          <div className="login-card" role="status">Checking saved demo session…</div>
        ) : !currentUser ? (
          <section className="login-card" aria-labelledby="login-heading">
            <span className="eyebrow">DEMO ACCESS</span>
            <h2 id="login-heading">{publicDemo ? "Start a demo session" : "Sign in to continue"}</h2>
            <p>{publicDemo ? "Explore a fresh fictional order in a 15-minute session." : "Use the local demo credentials in the README. Only orders linked to your account are available."}</p>
            <form onSubmit={handleLogin} className="login-form">
              {!publicDemo && <>
              <label htmlFor="demo-username">Demo username</label>
              <input id="demo-username" autoComplete="username" value={username} onChange={(event) => setUsername(event.target.value)} required disabled={authLoading} />
              <label htmlFor="demo-password">Password</label>
              <input id="demo-password" type="password" autoComplete="current-password" value={password} onChange={(event) => setPassword(event.target.value)} required disabled={authLoading} />
              </>}
              {authError && <p className="login-error" role="alert">{authError}</p>}
              <button className="send-button" type="submit" disabled={authLoading || (!publicDemo && (!username.trim() || !password))}>
                {authLoading ? "Starting…" : publicDemo ? "Start demo" : "Sign in"}
              </button>
            </form>
            <p className="login-hint">Use fictional information only. Sign out to clear the conversation and remove this tab’s access token.</p>
          </section>
        ) : (
        <div className="workspace-grid">
          <section className="chat-card" aria-labelledby="conversation-heading">
            <div className="chat-card-header">
              <div className="agent-identity">
                <span className="agent-avatar" aria-hidden="true"><BrandMark /></span>
                <span><h2 id="conversation-heading">Support assistant</h2><small>Intent-aware · tool-controlled</small></span>
              </div>
              <button
                className="clear-button"
                type="button"
                onClick={clearConversation}
                disabled={isLoading || messages.length === 0}
                aria-label="Clear conversation"
              >
                <TrashIcon /> <span>Clear</span>
              </button>
            </div>

            <div className="conversation" tabIndex={0} role="log" aria-label="Conversation history" aria-live="polite" aria-relevant="additions text">
              {messages.length === 0 ? (
                <div className="welcome-state">
                  <span className="welcome-mark" aria-hidden="true"><BrandMark /></span>
                  <span className="eyebrow">A CLEARER KIND OF SUPPORT</span>
                  <h3>{welcomeForCustomer(currentUser)}</h3>
                  <p>Choose a prompt to see how the agent checks the demo order before it answers.</p>
                  <div className="example-prompts" aria-label="Example customer requests">
                    {examples.map((example) => (
                      <button
                        className="example-prompt"
                        type="button"
                        key={example.label}
                        onClick={() => void submitMessage(publicDemo
                          ? example.message.replace("ORD-DEMO-1001", currentUser.customer_id.replace("CUST-", "ORD-"))
                          : currentUser.username === "demo-beta"
                          ? example.message.replace("1001", "1002") : example.message)}
                        disabled={isLoading}
                      >
                        <span className="example-icon" aria-hidden="true">{example.icon}</span>
                        <span>{example.label}</span>
                        <span className="example-arrow" aria-hidden="true">↗</span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="message-list">
                  {messages.map((message, index) => (
                    <article
                      className={`message-row message-row--${message.role}${message.error ? " message-row--error" : ""}`}
                      key={message.id}
                    >
                      {message.role === "assistant" && (
                        <span className={`message-avatar${message.error ? " message-avatar--error" : ""}`} aria-hidden="true">
                          {message.error ? <AlertIcon /> : <BrandMark />}
                        </span>
                      )}
                      <div className="message-content-wrap">
                        <div className="message-meta">
                          <strong>{message.role === "user" ? "You" : message.error ? "Connection issue" : "ReliableAI"}</strong>
                          {message.response && hasConfirmedSimulatedRefund(message.response) && (
                            <span className="message-simulated-tag">SIMULATED</span>
                          )}
                        </div>
                        <div className="message-bubble">{message.content}</div>
                        {message.response && <AgentSummary response={message.response} turn={Math.floor(index / 2) + 1} />}
                      </div>
                    </article>
                  ))}
                  {isLoading && (
                    <div className="message-row message-row--assistant" role="status" aria-label="Agent is processing">
                      <span className="message-avatar" aria-hidden="true"><BrandMark /></span>
                      <div className="loading-bubble"><span /><span /><span /><em>Checking the request</em></div>
                    </div>
                  )}
                  <div ref={messagesEndRef} />
                </div>
              )}
            </div>

            <form className="composer" onSubmit={handleSubmit}>
              <label className="sr-only" htmlFor="message-input">Your message</label>
              <textarea
                id="message-input"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={handleComposerKeyDown}
                placeholder="Ask about an order or refund…"
                maxLength={2000}
                rows={2}
                disabled={isLoading || !accessToken}
                aria-describedby="composer-hint"
              />
              <div className="composer-footer">
                <span id="composer-hint">Enter to send <span>·</span> Shift + Enter for a new line <span>·</span> {draft.length}/2,000</span>
                <button className="send-button" type="submit" disabled={isLoading || !draft.trim() || !accessToken}>
                  {isLoading ? <span className="send-spinner" /> : <SendIcon />}
                  <span>{isLoading ? "Sending" : "Send"}</span>
                </button>
              </div>
            </form>
            <div className="chat-footnote"><LockIcon /> Your message is sent to the configured ReliableAI backend.</div>
          </section>

          <div className="right-rail">
            <section className="run-summary-card" aria-label="Latest agent run">
              <div className="rail-card-heading">
                <span className="eyebrow">LATEST RUN</span>
                <span className={`run-indicator${latestResponse ? " run-indicator--ready" : ""}`} />
              </div>
              {!latestResponse ? (
                <div className="summary-placeholder">
                  <strong>Agent summary</strong>
                  <p>Intent, confidence, and tool counts will show after a response.</p>
                </div>
              ) : (
                <>
                  <div className={`latest-outcome${latestRefundConfirmed ? " latest-outcome--success" : ""}`}>
                    <span aria-hidden="true">{latestRefundConfirmed ? "✓" : latestResponse.tool_calls > 0 ? "↗" : "✳"}</span>
                    <strong>
                      {outcomeLabel(latestResponse, latestRefundConfirmed)}
                    </strong>
                  </div>
                  <dl className="rail-metrics">
                    <div><dt>Intent</dt><dd>{latestResponse.predicted_intent.replaceAll("_", " ")}</dd></div>
                    <div><dt>Confidence</dt><dd>{Math.round(latestResponse.confidence * 100)}%</dd></div>
                    <div><dt>Steps</dt><dd>{latestResponse.agent_steps}</dd></div>
                    <div><dt>Tool calls</dt><dd>{latestResponse.tool_calls}</dd></div>
                  </dl>
                  <div className="rail-termination"><span>Termination</span><strong>{latestResponse.termination_reason.replaceAll("_", " ")}</strong></div>
                  {latestRefundConfirmed && <div className="simulated-note">Simulated only · no money moved</div>}
                </>
              )}
              {latestResponse && !latestRefundConfirmed && (
                <span className={`latest-refund-state${latestResponse.execution_trace.some((step) => step.tool_name === "request_refund") ? " latest-refund-state--caution" : ""}`}>
                  {latestResponse.execution_trace.some((step) => step.tool_name === "request_refund")
                    ? "No successful refund result confirmed"
                    : "No refund action was requested"}
                </span>
              )}
            </section>

            <TracePanel response={latestResponse} loading={isLoading} />

            <div className="safety-card">
              <span className="safety-card-icon" aria-hidden="true"><ShieldIcon /></span>
              <div><strong>Tools stay in bounds</strong><p>Order ownership and refund rules are checked by the backend tools. This demo has no access to real accounts or payments.</p></div>
            </div>
          </div>
        </div>
        )}

        <footer className="page-footer">
          <span>ReliableAI <span className="footer-separator">·</span> Agent reliability demo</span>
          <span><span className="footer-dot" /> {publicDemo ? "Public demo" : "Local sandbox"}</span>
        </footer>
      </main>
    </div>
  );
}

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <path d="M16 3.5 27 10v12L16 28.5 5 22V10l11-6.5Z" stroke="currentColor" strokeWidth="1.7" />
      <path d="m10.5 16 3.5 3.5 7.5-8" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function ShieldIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M12 3 20 6v5c0 5.1-3.3 8.7-8 10-4.7-1.3-8-4.9-8-10V6l8-3Z" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="m8.5 12 2.2 2.2 4.8-5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function PersonIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <circle cx="10" cy="6.5" r="3" stroke="currentColor" strokeWidth="1.4" />
      <path d="M4.2 17c.5-3 2.5-4.5 5.8-4.5s5.3 1.5 5.8 4.5" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path d="M3.5 5h11M7 5V3.5h4V5m2.5 0-.6 9H5.1l-.6-9M7.5 7.5v4.5m3-4.5v4.5" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg viewBox="0 0 18 18" fill="none" aria-hidden="true">
      <path d="m3 8.5 11-5-4.5 11-1.8-4.2L3 8.5Z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
      <path d="m7.7 10.3 3.1-3.1" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}

function AlertIcon() {
  return (
    <svg viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <circle cx="10" cy="10" r="7" stroke="currentColor" strokeWidth="1.5" />
      <path d="M10 6.5v4m0 2.8h.01" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="3" y="7" width="10" height="7" rx="2" stroke="currentColor" strokeWidth="1.3" />
      <path d="M5.5 7V4.8a2.5 2.5 0 0 1 5 0V7" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" />
    </svg>
  );
}

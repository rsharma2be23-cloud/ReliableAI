import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import AgentSummary from "./components/AgentSummary";
import TracePanel from "./components/TracePanel";
import {
  AgentApiError,
  hasConfirmedSimulatedRefund,
  safeAssistantMessage,
  sendAgentChat,
  type AgentChatResponse,
} from "./api/agent";
import "./App.css";

type DemoCustomer = {
  id: string;
  label: string;
};

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  response?: AgentChatResponse;
  error?: boolean;
};

const demoCustomers: DemoCustomer[] = [
  { id: "CUST-DEMO-ALPHA", label: "Alex Morgan · Alpha" },
  { id: "CUST-DEMO-BETA", label: "Jamie Rivera · Beta" },
  { id: "CUST-DEMO-GAMMA", label: "Taylor Quinn · Gamma" },
];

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

function welcomeForCustomer(label: string): string {
  const firstName = label.split(" ")[0];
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
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [customerId, setCustomerId] = useState(demoCustomers[0].id);
  const [isLoading, setIsLoading] = useState(false);
  const [latestResponse, setLatestResponse] = useState<AgentChatResponse | null>(null);
  const [latestRefundConfirmed, setLatestRefundConfirmed] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const selectedCustomer = demoCustomers.find((customer) => customer.id === customerId) ?? demoCustomers[0];

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isLoading]);

  async function submitMessage(text: string) {
    const content = text.trim();
    if (!content || isLoading) return;

    setMessages((current) => [
      ...current,
      { id: newMessageId(), role: "user", content },
    ]);
    setDraft("");
    setIsLoading(true);
    setLatestResponse(null);
    setLatestRefundConfirmed(false);

    try {
      const response = await sendAgentChat({ text: content, customer_id: customerId });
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
      const message =
        error instanceof AgentApiError
          ? error.message
          : "Could not connect to the ReliableAI backend. Check that it is running.";
      setMessages((current) => [
        ...current,
        { id: newMessageId(), role: "assistant", content: message, error: true },
      ]);
    } finally {
      setIsLoading(false);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void submitMessage(draft);
  }

  function handleComposerKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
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
        <span className="sandbox-pill"><span /> Sandbox</span>
      </header>

      <main className="page-shell" id="main-content">
        <section className="page-intro" aria-labelledby="page-title">
          <div>
            <div className="intro-kicker"><span /> RELIABLEAI · CUSTOMER SUPPORT</div>
            <h1 id="page-title">Support, made <em>reliable.</em></h1>
            <p>Ask a question and follow the agent’s decisions, tool calls, and safe stopping point.</p>
          </div>
          <div className="demo-notice" role="note">
            <span className="notice-icon" aria-hidden="true"><ShieldIcon /></span>
            <span><strong>Demo environment</strong><br />No customer authentication or real payments. Refunds are simulated.</span>
          </div>
        </section>

        <div className="demo-context" role="group" aria-label="Demo customer context">
          <div className="context-copy">
            <span className="context-avatar" aria-hidden="true"><PersonIcon /></span>
            <span><strong>Customer context</strong><small>Fictional profile · not authenticated</small></span>
          </div>
          <label className="customer-select-label" htmlFor="demo-customer">Demo customer</label>
          <select
            id="demo-customer"
            className="customer-select"
            value={customerId}
            disabled={isLoading}
            onChange={(event) => setCustomerId(event.target.value)}
          >
            {demoCustomers.map((customer) => (
              <option key={customer.id} value={customer.id}>{customer.label} · {customer.id}</option>
            ))}
          </select>
          <span className="context-auth-label"><LockIcon /> Demo only</span>
        </div>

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

            <div className="conversation" role="log" aria-live="polite" aria-relevant="additions text">
              {messages.length === 0 ? (
                <div className="welcome-state">
                  <span className="welcome-mark" aria-hidden="true"><BrandMark /></span>
                  <span className="eyebrow">A CLEARER KIND OF SUPPORT</span>
                  <h3>{welcomeForCustomer(selectedCustomer.label)}</h3>
                  <p>Choose a prompt to see how the agent checks the demo order before it answers.</p>
                  <div className="example-prompts" aria-label="Example customer requests">
                    {examples.map((example) => (
                      <button
                        className="example-prompt"
                        type="button"
                        key={example.label}
                        onClick={() => void submitMessage(example.message)}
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
                  {messages.map((message) => (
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
                        {message.response && <AgentSummary response={message.response} />}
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
                disabled={isLoading}
                aria-describedby="composer-hint"
              />
              <div className="composer-footer">
                <span id="composer-hint">Enter to send <span>·</span> Shift + Enter for a new line <span>·</span> {draft.length}/2,000</span>
                <button className="send-button" type="submit" disabled={isLoading || !draft.trim()}>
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

            <TracePanel response={latestResponse} />

            <div className="safety-card">
              <span className="safety-card-icon" aria-hidden="true"><ShieldIcon /></span>
              <div><strong>Tools stay in bounds</strong><p>Order ownership and refund rules are checked by the backend tools. This demo has no access to real accounts or payments.</p></div>
            </div>
          </div>
        </div>

        <footer className="page-footer">
          <span>ReliableAI <span className="footer-separator">·</span> Agent reliability demo</span>
          <span><span className="footer-dot" /> Local sandbox</span>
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

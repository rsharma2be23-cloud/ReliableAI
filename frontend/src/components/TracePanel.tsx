import type { AgentChatResponse } from "../api/agent";

type TracePanelProps = {
  loading?: boolean;
  response: AgentChatResponse | null;
};

const statusLabels: Record<string, string> = {
  ORDER_FOUND: "Order found",
  ORDER_NOT_FOUND: "No matching order",
  ELIGIBLE: "Eligible for a simulation",
  ALREADY_REFUNDED: "Existing refund record",
  ORDER_NOT_DELIVERED: "Order not delivered",
  NOT_REFUND_ELIGIBLE: "Not eligible",
  REFUND_CREATED: "Simulated refund created",
  IDEMPOTENT_REPLAY: "Safe retry · existing result",
  IDEMPOTENCY_KEY_CONFLICT: "Request safely rejected",
  DATABASE_ERROR: "Tool failed safely",
  direct_response: "Answered without a tool",
  provider_error: "Provider unavailable",
  provider_rate_limited: "Provider is busy",
  request_timeout: "Request timed out",
  rejected_unknown_tool: "Unsupported tool stopped",
  rejected_invalid_arguments: "Invalid tool request stopped",
  rejected_repeated_call: "Repeated call stopped",
  not_executed_limit: "Stopped at tool limit",
};

export function formatTerminationReason(reason: string): string {
  const labels: Record<string, string> = {
    completed: "Completed",
    max_steps: "Step limit reached",
    max_tool_calls: "Tool-call limit reached",
    repeated_tool_call: "Repeated call stopped",
    unknown_tool: "Unsupported tool stopped",
    invalid_tool_arguments: "Invalid tool request stopped",
    provider_error: "Provider unavailable",
    provider_rate_limited: "Provider is busy",
    request_timeout: "Request timed out",
    intent_unavailable: "Intent service unavailable",
  };
  return labels[reason] ?? "Stopped safely";
}

function statusLabel(status: string | null): string {
  if (!status) return "No status provided";
  return statusLabels[status] ?? "Step completed";
}

function statusTone(status: string | null): string {
  if (
    status === "DATABASE_ERROR" ||
    status === "ORDER_NOT_FOUND" ||
    status === "ALREADY_REFUNDED" ||
    status === "ORDER_NOT_DELIVERED" ||
    status === "NOT_REFUND_ELIGIBLE" ||
    status === "IDEMPOTENCY_KEY_CONFLICT" ||
    status?.startsWith("rejected_") ||
    status === "not_executed_limit" ||
    status === "provider_error" ||
    status === "request_timeout"
  ) {
    return "trace-status trace-status--caution";
  }
  if (status === "REFUND_CREATED" || status === "IDEMPOTENT_REPLAY") {
    return "trace-status trace-status--success";
  }
  return "trace-status";
}

export default function TracePanel({ response, loading }: TracePanelProps) {
  const trace = response?.execution_trace ?? [];

  return (
    <aside className="trace-panel" aria-labelledby="trace-heading">
      <div className="panel-heading">
        <div>
          <span className="eyebrow">TRANSPARENCY</span>
          <h2 id="trace-heading">Agent activity</h2>
        </div>
        <span className={`trace-live ${response ? "trace-live--done" : ""}`}>
          <span /> {loading ? "Working" : response ? "Latest run" : "Ready"}
        </span>
      </div>

      {loading ? <p className="trace-no-steps">Waiting for the agent’s decision…</p> : !response ? (
        <div className="trace-empty">
          <span className="trace-empty-icon" aria-hidden="true">
            <TraceIcon />
          </span>
          <h3>Nothing to trace yet</h3>
          <p>When the agent responds, its tool decisions and safe stopping point will appear here.</p>
        </div>
      ) : (
        <>
          {response.provider && <p className="provider-line">
            {response.fallback_reason === "missing_credentials"
              ? "Offline fallback · No provider key configured. Using the deterministic simulator."
              : response.provider === "fake" ? "Deterministic simulator" : "OpenAI-compatible provider"}
            {response.provider_retries ? ` · Retries ${response.provider_retries}` : ""}
          </p>}
          {trace.length > 0 ? (
            <ol className="trace-list">
              {trace.map((step, index) => {
                const name = step.tool_name || "Assistant response";
                const status = step.tool_result_status;
                const argumentCount = Object.keys(step.validated_arguments ?? {}).length;
                return (
                  <li className="trace-item" key={`${step.step_number}-${index}`}>
                    <span className="trace-number">{String(step.step_number).padStart(2, "0")}</span>
                    <div className="trace-item-body">
                      <div className="trace-item-topline">
                        <span className="trace-tool-name">{name}</span>
                        {typeof step.duration_ms === "number" && (
                          <span className="trace-duration">{Number(step.duration_ms.toFixed(2))} ms</span>
                        )}
                      </div>
                      <span className={statusTone(status)}>{status === "direct_response" && response.tool_calls > 0
                        ? "Answered from tool results" : statusLabel(status)}</span>
                      {step.provider_ms != null && <span className="trace-arguments">Provider time {step.provider_ms.toFixed(2)} ms</span>}
                      {step.tool_name && (
                        <span className="trace-arguments">
                          {argumentCount > 0 ? "Sensitive arguments hidden" : "Arguments unavailable"}
                        </span>
                      )}
                      {step.termination_reason && (
                        <span className="trace-termination">{formatTerminationReason(step.termination_reason)}</span>
                      )}
                    </div>
                  </li>
                );
              })}
            </ol>
          ) : (
            <p className="trace-no-steps">The response did not include step details.</p>
          )}

          <div className="trace-final-state">
            <span className="trace-final-icon" aria-hidden="true">·</span>
            <div>
              <span className="eyebrow">FINAL STATE</span>
              <strong>{formatTerminationReason(response.termination_reason)}</strong>
            </div>
          </div>
        </>
      )}

      <div className="trace-privacy">
        <LockIcon />
        <span>Customer and order identifiers are hidden in this activity view.</span>
      </div>
    </aside>
  );
}

function TraceIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path d="M6 5h12M6 12h8M6 19h5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
      <circle cx="18" cy="12" r="2" stroke="currentColor" strokeWidth="1.7" />
      <circle cx="14" cy="19" r="2" stroke="currentColor" strokeWidth="1.7" />
      <circle cx="4" cy="5" r="2" fill="currentColor" />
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

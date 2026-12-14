import {
  hasConfirmedSimulatedRefund,
  type AgentChatResponse,
} from "../api/agent";
import { formatTerminationReason } from "./TracePanel";

type AgentSummaryProps = {
  response: AgentChatResponse;
  turn: number;
};

function statusFor(response: AgentChatResponse): { label: string; tone: string } {
  const statuses = response.execution_trace.map((step) => step.tool_result_status);
  if (response.termination_reason !== "completed") {
    return { label: "Stopped safely", tone: "summary-outcome--caution" };
  }
  if (hasConfirmedSimulatedRefund(response)) {
    return { label: "Simulated refund confirmed", tone: "summary-outcome--success" };
  }
  if (response.execution_trace.some((step) => step.tool_name === "request_refund")) {
    return { label: "Refund not confirmed", tone: "summary-outcome--caution" };
  }
  if (statuses.includes("ORDER_NOT_FOUND")) {
    return { label: "No matching demo order", tone: "summary-outcome--caution" };
  }
  if (statuses.includes("DATABASE_ERROR")) {
    return { label: "Tool failed safely", tone: "summary-outcome--caution" };
  }
  if (
    statuses.some((status) =>
      ["ORDER_NOT_DELIVERED", "NOT_REFUND_ELIGIBLE", "IDEMPOTENCY_KEY_CONFLICT"].includes(status ?? ""),
    )
  ) {
    return { label: "Request safely rejected", tone: "summary-outcome--caution" };
  }
  if (response.tool_calls === 0) {
    return { label: "Answered without a tool", tone: "summary-outcome--neutral" };
  }
  return { label: "Tool activity complete", tone: "summary-outcome--success" };
}

export default function AgentSummary({ response, turn }: AgentSummaryProps) {
  const status = statusFor(response);
  return (
    <div className="agent-summary" role="group" aria-label={`Agent run summary ${turn}`}>
      <div className={`summary-outcome ${status.tone}`}>
        <span className="summary-outcome-dot" aria-hidden="true" />
        {status.label}
      </div>
      <dl className="summary-stats">
        <div>
          <dt>Intent</dt>
          <dd>{response.predicted_intent.replaceAll("_", " ")}</dd>
        </div>
        <div>
          <dt>Confidence</dt>
          <dd>{Math.round(response.confidence * 100)}%</dd>
        </div>
        <div>
          <dt>Steps</dt>
          <dd>{response.agent_steps}</dd>
        </div>
        <div>
          <dt>Tool calls</dt>
          <dd>{response.tool_calls}</dd>
        </div>
      </dl>
      {response.requires_fallback && <p className="confidence-note">
        Low confidence · The intent is a suggestion. Check the tool result for the outcome.
      </p>}
      <div className="summary-termination">
        <span>Termination</span>
        <strong>{formatTerminationReason(response.termination_reason)}</strong>
      </div>
      {hasConfirmedSimulatedRefund(response) && (
        <p className="refund-disclaimer">Demo record only · no money was transferred.</p>
      )}
    </div>
  );
}

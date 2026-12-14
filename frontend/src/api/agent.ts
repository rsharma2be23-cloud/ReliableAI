export type AgentTraceStep = {
  provider_ms?: number;
  step_number: number;
  tool_name: string | null;
  validated_arguments: Record<string, unknown>;
  tool_result_status: string | null;
  duration_ms?: number | null;
  termination_reason: string | null;
};

export type AgentChatResponse = {
  provider?: "fake" | "openai";
  provider_retries?: number;
  requires_fallback?: boolean;
  fallback_reason?: string;
  assistant_message: string;
  predicted_intent: string;
  confidence: number;
  agent_steps: number;
  tool_calls: number;
  termination_reason: string;
  execution_trace: AgentTraceStep[];
};

export type AgentChatInput = {
  text: string;
  accessToken: string;
};

const terminationReasons = new Set([
  "completed",
  "max_steps",
  "max_tool_calls",
  "repeated_tool_call",
  "unknown_tool",
  "invalid_tool_arguments",
  "provider_error",
  "provider_rate_limited",
  "request_timeout",
  "intent_unavailable",
]);

const configuredBaseUrl = import.meta.env.VITE_RELIABLEAI_API_BASE_URL?.trim() ?? "";
const apiBaseUrl = configuredBaseUrl.replace(/\/+$/, "");
const REQUEST_TIMEOUT_MS = 20_000;

export class AgentApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = "AgentApiError";
  }
}

function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return `web-${crypto.randomUUID()}`;
  }
  return `web-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseTrace(value: unknown): AgentTraceStep[] {
  if (!Array.isArray(value)) {
    throw new AgentApiError("The agent returned an invalid execution trace.");
  }
  return value.map((item, index) => {
    if (!isRecord(item)) {
      throw new AgentApiError("The agent returned an invalid execution trace.");
    }
    const stepNumber = item.step_number;
    const duration = item.duration_ms;
    if (
      typeof stepNumber !== "number" ||
      !Number.isInteger(stepNumber) ||
      stepNumber < 1 ||
      (duration != null && (typeof duration !== "number" || !Number.isFinite(duration) || duration < 0))
    ) {
      throw new AgentApiError("The agent returned an invalid execution trace.");
    }
    return {
      step_number: stepNumber || index + 1,
      provider_ms: typeof item.provider_ms === "number" && item.provider_ms >= 0 ? item.provider_ms : undefined,
      tool_name: typeof item.tool_name === "string" && ["lookup_order", "check_refund_eligibility", "request_refund"].includes(item.tool_name)
        ? item.tool_name : null,
      validated_arguments: isRecord(item.validated_arguments) ? item.validated_arguments : {},
      tool_result_status:
        typeof item.tool_result_status === "string" ? item.tool_result_status : null,
      duration_ms: typeof duration === "number" ? duration : null,
      termination_reason:
        typeof item.termination_reason === "string" ? item.termination_reason : null,
    };
  });
}

export function parseAgentChatResponse(value: unknown): AgentChatResponse {
  if (!isRecord(value)) {
    throw new AgentApiError("The agent returned an invalid response.");
  }
  const {
    assistant_message: assistantMessage,
    predicted_intent: predictedIntent,
    confidence,
    agent_steps: agentSteps,
    tool_calls: toolCalls,
    termination_reason: terminationReason,
  } = value;
  if (
    typeof assistantMessage !== "string" ||
    typeof predictedIntent !== "string" ||
    typeof confidence !== "number" ||
    !Number.isFinite(confidence) ||
    confidence < 0 ||
    confidence > 1 ||
    typeof agentSteps !== "number" ||
    !Number.isInteger(agentSteps) ||
    agentSteps < 0 ||
    typeof toolCalls !== "number" ||
    !Number.isInteger(toolCalls) ||
    toolCalls < 0 ||
    typeof terminationReason !== "string" ||
    !terminationReasons.has(terminationReason)
  ) {
    throw new AgentApiError("The agent returned an invalid response.");
  }
  return {
    assistant_message: assistantMessage,
    predicted_intent: predictedIntent,
    confidence,
    agent_steps: agentSteps,
    tool_calls: toolCalls,
    termination_reason: terminationReason,
    execution_trace: parseTrace(value.execution_trace),
    provider: value.provider === "fake" || value.provider === "openai" ? value.provider : undefined,
    provider_retries: typeof value.provider_retries === "number" && Number.isInteger(value.provider_retries) ? value.provider_retries : undefined,
    requires_fallback: value.requires_fallback === true,
    fallback_reason: typeof value.fallback_reason === "string" ? value.fallback_reason : undefined,
  };
}

async function responseJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new AgentApiError("The backend returned an unreadable response.", response.status);
  }
}

function safeHttpMessage(status: number): string {
  if (status === 401) return "Your demo session expired. Please sign in again.";
  if (status === 422) return "Check the message and selected demo customer, then try again.";
  if (status === 429) return "The support service is busy. Please try again shortly.";
  if (status === 503) return "The support agent is not ready. Check backend readiness and model availability.";
  return `The support request could not be completed (HTTP ${status}).`;
}

export async function sendAgentChat(
  input: AgentChatInput,
  fetchImplementation: typeof fetch = fetch,
): Promise<AgentChatResponse> {
  const text = input.text.trim();
  if (!input.accessToken || !text || text.length > 2000) {
    throw new AgentApiError("Enter a message between 1 and 2,000 characters.");
  }

  const controller = new AbortController();
  let timedOut = false;
  const timeout = window.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, REQUEST_TIMEOUT_MS);

  try {
    const response = await fetchImplementation(`${apiBaseUrl}/api/v1/agent/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        Authorization: `Bearer ${input.accessToken}`,
      },
      body: JSON.stringify({
        text,
        idempotency_key: newIdempotencyKey(),
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new AgentApiError(safeHttpMessage(response.status), response.status);
    }
    return parseAgentChatResponse(await responseJson(response));
  } catch (error) {
    if (error instanceof AgentApiError) throw error;
    if (timedOut) {
      throw new AgentApiError("No response arrived in time. Check the order before repeating a refund request.");
    }
    throw new AgentApiError("Could not connect to the ReliableAI backend. Check that it is running.");
  } finally {
    window.clearTimeout(timeout);
  }
}

const refundSuccessClaim =
  /\b(?:simulated\s+)?refund\b.{0,60}\b(?:created|recorded|processed|issued|transferred|sent)\b/i;
const refundFailureLanguage =
  /\b(?:no|not|never|already|couldn't|could not|wasn't|was not|isn't|is not)\b.{0,35}\brefund\b|\brefund\b.{0,35}\b(?:not|never|already|wasn't|was not|isn't|is not)\b/i;

export function hasConfirmedSimulatedRefund(response: AgentChatResponse): boolean {
  return response.execution_trace.some(
    (step) =>
      step.tool_name === "request_refund" &&
      (step.tool_result_status === "REFUND_CREATED" ||
        step.tool_result_status === "IDEMPOTENT_REPLAY"),
  );
}

export function safeAssistantMessage(response: AgentChatResponse): string {
  const message = response.assistant_message;
  if (
    refundSuccessClaim.test(message) &&
    !refundFailureLanguage.test(message) &&
    !hasConfirmedSimulatedRefund(response)
  ) {
    return "I can't confirm a refund was created because the backend did not report a successful simulated refund.";
  }
  return message;
}

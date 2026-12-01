import { describe, expect, it, vi } from "vitest";
import {
  hasConfirmedSimulatedRefund,
  parseAgentChatResponse,
  safeAssistantMessage,
  sendAgentChat,
  type AgentChatResponse,
} from "./agent";

const baseResponse: AgentChatResponse = {
  assistant_message: "I checked the order.",
  predicted_intent: "order_status",
  confidence: 0.91,
  agent_steps: 1,
  tool_calls: 1,
  termination_reason: "completed",
  execution_trace: [{
    step_number: 1,
    tool_name: "lookup_order",
    validated_arguments: { order_id: "ORD-DEMO-1001" },
    tool_result_status: "ORDER_FOUND",
    duration_ms: 8,
    termination_reason: null,
  }],
};

describe("agent API client", () => {
  it("constructs the chat request using the backend contract", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(baseResponse));
    await sendAgentChat({ text: "  Where is my order?  ", accessToken: "signed-token" }, fetchMock);

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/agent/chat");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({
      "Content-Type": "application/json",
      Accept: "application/json",
      Authorization: "Bearer signed-token",
    });
    const body = JSON.parse(String(init.body)) as Record<string, string>;
    expect(body).toMatchObject({ text: "Where is my order?" });
    expect(body).not.toHaveProperty("customer_id");
    expect(body.idempotency_key).toMatch(/^web-/);
  });

  it("does not expose backend error details", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ detail: "sqlite secret path" }, { status: 503 }));
    await expect(sendAgentChat({ text: "Help", accessToken: "signed-token" }, fetchMock))
      .rejects.toThrow("The support agent is not ready. Check backend readiness and model availability.");
  });

  it("reports an expired authentication session safely", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ detail: "private token detail" }, { status: 401 }));
    await expect(sendAgentChat({ text: "Help", accessToken: "expired" }, fetchMock))
      .rejects.toThrow("Your demo session expired. Please sign in again.");
  });

  it("rejects malformed backend responses", () => {
    expect(() => parseAgentChatResponse({ assistant_message: "okay" })).toThrow("invalid response");
  });
});

describe("simulated refund confirmation", () => {
  it.each(["REFUND_CREATED", "IDEMPOTENT_REPLAY"])("confirms only backend success status %s", (status) => {
    const response = {
      ...baseResponse,
      assistant_message: "A simulated refund was created.",
      execution_trace: [{
        step_number: 1,
        tool_name: "request_refund",
        validated_arguments: {},
        tool_result_status: status,
        duration_ms: 4,
        termination_reason: null,
      }],
    };
    expect(hasConfirmedSimulatedRefund(response)).toBe(true);
    expect(safeAssistantMessage(response)).toBe(response.assistant_message);
  });

  it("does not show a successful refund claim after tool failure", () => {
    const response = {
      ...baseResponse,
      assistant_message: "Your refund was created.",
      execution_trace: [{
        step_number: 1,
        tool_name: "request_refund",
        validated_arguments: {},
        tool_result_status: "DATABASE_ERROR",
        duration_ms: 4,
        termination_reason: null,
      }],
    };
    expect(hasConfirmedSimulatedRefund(response)).toBe(false);
    expect(safeAssistantMessage(response)).toBe(
      "I can't confirm a refund was created because the backend did not report a successful simulated refund.",
    );
  });
});

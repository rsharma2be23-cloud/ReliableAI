import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { AgentApiError, sendAgentChat, type AgentChatResponse } from "./api/agent";
import { fetchCurrentUser, loginDemo } from "./api/auth";

vi.mock("./api/agent", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api/agent")>();
  return { ...actual, sendAgentChat: vi.fn() };
});
vi.mock("./api/auth", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./api/auth")>();
  return { ...actual, loginDemo: vi.fn(), fetchCurrentUser: vi.fn() };
});

const toolResponse: AgentChatResponse = {
  assistant_message: "The order was delivered.",
  predicted_intent: "order_status",
  confidence: 0.89,
  agent_steps: 2,
  tool_calls: 1,
  termination_reason: "completed",
  execution_trace: [{
    step_number: 1,
    tool_name: "lookup_order",
    validated_arguments: { order_id: "ORD-DEMO-1001", customer_id: "CUST-DEMO-ALPHA" },
    tool_result_status: "ORDER_FOUND",
    duration_ms: 12,
    termination_reason: null,
  }],
};

beforeEach(() => {
  sessionStorage.clear();
  vi.mocked(sendAgentChat).mockReset();
  vi.mocked(loginDemo).mockReset();
  vi.mocked(fetchCurrentUser).mockReset();
});

async function signIn(user: ReturnType<typeof userEvent.setup>) {
  vi.mocked(loginDemo).mockResolvedValueOnce({
    access_token: "signed-test-token",
    token_type: "bearer",
    expires_in: 1800,
    user: { username: "demo-alpha", customer_id: "CUST-DEMO-ALPHA" },
  });
  await user.type(screen.getByLabelText("Password"), "AlphaDemo-2026!");
  await user.click(screen.getByRole("button", { name: "Sign in" }));
  await screen.findByRole("textbox", { name: "Your message" });
}

describe("support chat", () => {
  it("shows loading state, then renders response trace without identifiers", async () => {
    let finish!: (response: AgentChatResponse) => void;
    vi.mocked(sendAgentChat).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    const user = userEvent.setup();
    render(<App />);
    await signIn(user);
    await user.type(screen.getByRole("textbox", { name: "Your message" }), "Where is my order?");
    await user.click(screen.getByRole("button", { name: "Send" }));

    expect(screen.getByRole("status", { name: "Agent is processing" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sending" })).toBeDisabled();
    finish(toolResponse);

    expect(await screen.findByText("The order was delivered.")).toBeInTheDocument();
    expect(screen.getByText("lookup_order")).toBeInTheDocument();
    expect(screen.getByText("Order found")).toBeInTheDocument();
    expect(screen.getByText("12 ms")).toBeInTheDocument();
    expect(screen.queryByText("Answered without a tool")).not.toBeInTheDocument();
    const activityPanel = screen.getByRole("complementary");
    expect(activityPanel).not.toHaveTextContent("ORD-DEMO-1001");
    expect(activityPanel).not.toHaveTextContent("CUST-DEMO-ALPHA");
    expect(screen.getAllByText("Tool activity complete").length).toBe(2);
  });

  it("handles backend errors with a safe message", async () => {
    vi.mocked(sendAgentChat).mockResolvedValueOnce(undefined as unknown as AgentChatResponse);
    const user = userEvent.setup();
    render(<App />);
    await signIn(user);
    await user.type(screen.getByRole("textbox", { name: "Your message" }), "Help me");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText("Could not connect to the ReliableAI backend. Check that it is running.")).toBeInTheDocument();
    expect(screen.queryByRole("status", { name: "Agent is processing" })).not.toBeInTheDocument();
  });

  it("shows simulated refund success only when the trace confirms it", async () => {
    const refundResponse: AgentChatResponse = {
      ...toolResponse,
      assistant_message: "A simulated refund was created.",
      predicted_intent: "refund_request",
      execution_trace: [{ ...toolResponse.execution_trace[0], tool_name: "request_refund", tool_result_status: "REFUND_CREATED" }],
    };
    vi.mocked(sendAgentChat).mockResolvedValueOnce(refundResponse);
    render(<App />);
    const user = userEvent.setup();
    await signIn(user);
    await user.type(screen.getByRole("textbox", { name: "Your message" }), "Refund this order");
    await user.keyboard("{Enter}");
    expect(await screen.findByText("A simulated refund was created.")).toBeInTheDocument();
    expect(screen.getAllByText("Simulated refund confirmed").length).toBeGreaterThan(0);
    expect(screen.getByText("Demo record only · no money was transferred.")).toBeInTheDocument();
  });

  it("does not falsely confirm refund success on tool failure", async () => {
    vi.mocked(sendAgentChat).mockResolvedValueOnce({
      ...toolResponse,
      assistant_message: "Your refund was created.",
      predicted_intent: "refund_request",
      execution_trace: [{ ...toolResponse.execution_trace[0], tool_name: "request_refund", tool_result_status: "DATABASE_ERROR" }],
    });
    const user = userEvent.setup();
    render(<App />);
    await signIn(user);
    await user.type(screen.getByRole("textbox", { name: "Your message" }), "Refund this order");
    await user.keyboard("{Enter}");
    expect(await screen.findByText(/can't confirm a refund was created/i)).toBeInTheDocument();
    expect(screen.getAllByText("Refund not confirmed").length).toBeGreaterThan(0);
    expect(screen.queryByText("Simulated refund confirmed")).not.toBeInTheDocument();
  });

  it("supports Shift+Enter without sending", async () => {
    const user = userEvent.setup();
    render(<App />);
    await signIn(user);
    const input = screen.getByRole("textbox", { name: "Your message" });
    await user.type(input, "First line");
    await user.keyboard("{Shift>}{Enter}{/Shift}");
    expect(input).toHaveValue("First line\n");
    expect(sendAgentChat).not.toHaveBeenCalled();
  });

  it("requires demo sign-in before chat and displays the authenticated identity", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Sign in to continue" })).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Your message" })).not.toBeInTheDocument();
    expect(sendAgentChat).not.toHaveBeenCalled();

    const user = userEvent.setup();
    await signIn(user);
    expect(screen.getByText("CUST-DEMO-ALPHA")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
    expect(sessionStorage.getItem("reliableai_demo_token")).toBe("signed-test-token");
    await user.click(screen.getByRole("button", { name: "Log out" }));
    expect(await screen.findByRole("heading", { name: "Sign in to continue" })).toBeInTheDocument();
    expect(sessionStorage.getItem("reliableai_demo_token")).toBeNull();
  });

  it("restores a saved token only after fetching the current profile", async () => {
    sessionStorage.setItem("reliableai_demo_token", "saved-token");
    vi.mocked(fetchCurrentUser).mockResolvedValueOnce({
      username: "demo-beta",
      customer_id: "CUST-DEMO-BETA",
    });
    render(<App />);
    expect(await screen.findByRole("textbox", { name: "Your message" })).toBeInTheDocument();
    expect(fetchCurrentUser).toHaveBeenCalledWith("saved-token");
    expect(screen.getByText("CUST-DEMO-BETA")).toBeInTheDocument();
  });

  it("clears an expired token and returns to sign-in", async () => {
    vi.mocked(sendAgentChat).mockRejectedValueOnce(
      new AgentApiError("Your demo session expired. Please sign in again.", 401),
    );
    const user = userEvent.setup();
    render(<App />);
    await signIn(user);
    await user.type(screen.getByRole("textbox", { name: "Your message" }), "Where is my order?");
    await user.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByRole("heading", { name: "Sign in to continue" })).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent("Your demo session expired. Please sign in again.");
    expect(sessionStorage.getItem("reliableai_demo_token")).toBeNull();
  });
});

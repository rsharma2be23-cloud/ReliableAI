import { describe, expect, it, vi } from "vitest";
import { fetchCurrentUser, loginDemo } from "./auth";

describe("authentication API client", () => {
  it("posts demo credentials and returns the token response", async () => {
    const result = {
      access_token: "signed-token",
      token_type: "bearer" as const,
      expires_in: 1800,
      user: { username: "demo-alpha", customer_id: "CUST-DEMO-ALPHA" },
    };
    const fetchMock = vi.fn().mockResolvedValue(Response.json(result));
    await expect(loginDemo("demo-alpha", "fictional-password", fetchMock)).resolves.toEqual(result);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/demo-login");
    expect(init.method).toBe("POST");
    expect(JSON.parse(String(init.body))).toEqual({
      username: "demo-alpha",
      password: "fictional-password",
    });
    expect(init.headers).not.toHaveProperty("Authorization");
  });

  it("sends the token to the current-user endpoint", async () => {
    const profile = { username: "demo-beta", customer_id: "CUST-DEMO-BETA" };
    const fetchMock = vi.fn().mockResolvedValue(Response.json(profile));
    await expect(fetchCurrentUser("signed-token", fetchMock)).resolves.toEqual(profile);
    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/api/v1/auth/me");
    expect(init.headers).toMatchObject({ Authorization: "Bearer signed-token" });
  });

  it("does not reveal server details for failed login", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ detail: "internal database" }, { status: 401 }));
    await expect(loginDemo("demo-alpha", "wrong", fetchMock))
      .rejects.toThrow("Invalid demo username or password.");
  });
});

export type AuthenticatedUser = {
  username: string;
  customer_id: string;
};

export type LoginResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: AuthenticatedUser;
};

const configuredBaseUrl = import.meta.env.VITE_RELIABLEAI_API_BASE_URL?.trim() ?? "";
const apiBaseUrl = configuredBaseUrl.replace(/\/+$/, "");
const REQUEST_TIMEOUT_MS = 20_000;

export class AuthApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = "AuthApiError";
  }
}

function messageForStatus(status: number): string {
  if (status === 401) return "Invalid demo username or password.";
  if (status === 422) return "Enter a valid demo username and password.";
  return `Authentication could not be completed (HTTP ${status}).`;
}

async function request<T>(
  path: string,
  init: RequestInit,
  fetchImplementation: typeof fetch,
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    const response = await fetchImplementation(`${apiBaseUrl}${path}`, {
      ...init,
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new AuthApiError(messageForStatus(response.status), response.status);
    }
    try {
      return (await response.json()) as T;
    } catch {
      throw new AuthApiError("The authentication service returned an unreadable response.", response.status);
    }
  } catch (error) {
    if (error instanceof AuthApiError) throw error;
    throw new AuthApiError("Could not connect to the ReliableAI backend.");
  } finally {
    window.clearTimeout(timeout);
  }
}

export function loginDemo(
  username: string,
  password: string,
  fetchImplementation: typeof fetch = fetch,
): Promise<LoginResponse> {
  return request<LoginResponse>(
    "/api/v1/auth/demo-login",
    {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ username, password }),
    },
    fetchImplementation,
  );
}

export function fetchCurrentUser(
  accessToken: string,
  fetchImplementation: typeof fetch = fetch,
): Promise<AuthenticatedUser> {
  return request<AuthenticatedUser>(
    "/api/v1/auth/me",
    {
      method: "GET",
      headers: { Accept: "application/json", Authorization: `Bearer ${accessToken}` },
    },
    fetchImplementation,
  );
}

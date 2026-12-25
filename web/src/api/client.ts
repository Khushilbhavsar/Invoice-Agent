/** A problem reported by the API, with a message that can be shown as it is. */
export class ApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
  }
}

const OFFLINE = new ApiError(
  "OFFLINE",
  "The server cannot be reached. Check that the app is still running.",
);

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw OFFLINE;
  }
  const body: unknown = await response.json().catch(() => null);
  if (response.ok) return body as T;

  const error = (body as { error?: { code: string; message: string } } | null)?.error;
  // Without our own error format, the reply came from the dev server because the API is down.
  throw error ? new ApiError(error.code, error.message) : OFFLINE;
}

export function send<T>(method: "POST" | "PATCH", path: string, body?: object): Promise<T> {
  if (!body) return request<T>(path, { method });
  return request<T>(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

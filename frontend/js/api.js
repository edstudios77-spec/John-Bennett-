// Thin REST client shared by every page.

export class ApiError extends Error {
  constructor(message, { status = null, cause } = {}) {
    super(message, { cause });
    this.name = "ApiError";
    this.status = status;
  }
}

export function createApiClient(baseUrl, { fetchImpl = globalThis.fetch, timeoutMs = 8000 } = {}) {
  async function request(path, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    let response;
    try {
      response = await fetchImpl(`${baseUrl}${path}`, {
        headers: { Accept: "application/json", ...options.headers },
        ...options,
        signal: controller.signal,
      });
    } catch (err) {
      const reason = err?.name === "AbortError" ? "Request timed out" : "Backend unreachable";
      throw new ApiError(reason, { cause: err });
    } finally {
      clearTimeout(timer);
    }

    if (!response.ok) {
      throw new ApiError(`Request failed with HTTP ${response.status}`, { status: response.status });
    }
    try {
      return await response.json();
    } catch (err) {
      throw new ApiError("Invalid JSON response", { status: response.status, cause: err });
    }
  }

  return {
    baseUrl,
    request,
    getHealth: () => request("/health"),
  };
}

import { test } from "node:test";
import assert from "node:assert/strict";

import { ApiError, createApiClient } from "../js/api.js";
import { getApiBaseUrl } from "../js/config.js";

const jsonResponse = (body, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

test("getHealth calls the health endpoint and returns JSON", async () => {
  let calledUrl;
  const api = createApiClient("http://api.test/api/v1", {
    fetchImpl: async (url) => {
      calledUrl = url;
      return jsonResponse({ status: "ok" });
    },
  });
  assert.deepEqual(await api.getHealth(), { status: "ok" });
  assert.equal(calledUrl, "http://api.test/api/v1/health");
});

test("non-2xx responses raise ApiError with status", async () => {
  const api = createApiClient("http://api.test", { fetchImpl: async () => jsonResponse({}, 503) });
  await assert.rejects(api.getHealth(), (err) => err instanceof ApiError && err.status === 503);
});

test("network failures raise 'Backend unreachable'", async () => {
  const api = createApiClient("http://api.test", {
    fetchImpl: async () => { throw new TypeError("fetch failed"); },
  });
  await assert.rejects(api.getHealth(), { name: "ApiError", message: "Backend unreachable" });
});

test("slow requests time out", async () => {
  const api = createApiClient("http://api.test", {
    timeoutMs: 20,
    fetchImpl: (_url, { signal }) =>
      new Promise((_resolve, reject) => {
        signal.addEventListener("abort", () =>
          reject(Object.assign(new Error("aborted"), { name: "AbortError" })));
      }),
  });
  await assert.rejects(api.getHealth(), { message: "Request timed out" });
});

test("api base URL comes from the meta tag, without trailing slash", () => {
  const doc = { querySelector: () => ({ getAttribute: () => "https://api.example.com/api/v1/" }) };
  assert.equal(getApiBaseUrl(doc), "https://api.example.com/api/v1");
});

test("api base URL falls back to localhost when no meta tag", () => {
  assert.equal(getApiBaseUrl({ querySelector: () => null }), "http://localhost:8000/api/v1");
});

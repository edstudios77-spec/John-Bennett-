// Frontend runtime configuration. Never put secrets here: everything in this
// folder is shipped to the browser.

const DEFAULT_API_BASE_URL = "http://localhost:8000/api/v1";

export function getApiBaseUrl(doc = globalThis.document) {
  const meta = doc?.querySelector?.('meta[name="api-base-url"]');
  const value = meta?.getAttribute("content")?.trim();
  return (value || DEFAULT_API_BASE_URL).replace(/\/+$/, "");
}

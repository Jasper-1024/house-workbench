import { readProjectApiConfig } from "./projectApiConfig.js";

export function resolveCopilotRunUrl(env = import.meta.env) {
  const { baseUrl } = readProjectApiConfig(env);
  const normalizedBaseUrl = typeof baseUrl === "string" ? baseUrl.replace(/\/$/, "") : "";
  return `${normalizedBaseUrl}/copilot/runs`;
}


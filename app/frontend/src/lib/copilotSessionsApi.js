import { readProjectApiConfig } from "./projectApiConfig.js";

async function readJsonResponse(response, fallbackMessage) {
  const responseText = await response.text();
  let payload = null;

  if (responseText) {
    try {
      payload = JSON.parse(responseText);
    } catch (error) {
      throw new Error(fallbackMessage);
    }
  }

  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string" ? payload.detail : fallbackMessage;
    const error = new Error(detail);
    error.payload = payload;
    error.status = response.status;
    throw error;
  }

  return payload;
}

function ensureFetchImpl(fetchImpl, actionLabel) {
  if (typeof fetchImpl !== "function") {
    throw new Error(`当前环境不支持 fetch，无法${actionLabel}。`);
  }
}

export async function fetchCopilotSessions({
  env = import.meta.env,
  fetchImpl = globalThis.fetch,
  limit = 50,
  offset = 0,
  signal = undefined
} = {}) {
  ensureFetchImpl(fetchImpl, "读取 Copilot 对话列表");

  const { baseUrl } = readProjectApiConfig(env);
  const url = `${baseUrl}/copilot/sessions?limit=${encodeURIComponent(
    String(limit)
  )}&offset=${encodeURIComponent(String(offset))}`;
  const response = signal ? await fetchImpl(url, { signal }) : await fetchImpl(url);

  const payload = await readJsonResponse(response, "读取 Copilot 对话列表失败。");
  if (!payload || !Array.isArray(payload.items)) {
    throw new Error("Copilot 对话列表响应格式无效。");
  }
  return payload;
}

export async function fetchCopilotSession(threadId, {
  env = import.meta.env,
  fetchImpl = globalThis.fetch,
  messageLimit = 500,
  signal = undefined
} = {}) {
  ensureFetchImpl(fetchImpl, "读取 Copilot 对话");

  if (!threadId) {
    const error = new Error("缺少 thread_id，无法读取 Copilot 对话。");
    error.status = 400;
    throw error;
  }

  const { baseUrl } = readProjectApiConfig(env);
  const url = `${baseUrl}/copilot/sessions/${encodeURIComponent(
    threadId
  )}?message_limit=${encodeURIComponent(String(messageLimit))}`;
  const response = signal ? await fetchImpl(url, { signal }) : await fetchImpl(url);

  const payload = await readJsonResponse(response, "读取 Copilot 对话失败。");
  if (!payload || !Array.isArray(payload.messages)) {
    throw new Error("Copilot 对话响应格式无效。");
  }
  return payload;
}

export async function deleteCopilotSession(threadId, {
  env = import.meta.env,
  fetchImpl = globalThis.fetch,
  signal = undefined
} = {}) {
  ensureFetchImpl(fetchImpl, "删除 Copilot 对话");

  if (!threadId) {
    const error = new Error("缺少 thread_id，无法删除 Copilot 对话。");
    error.status = 400;
    throw error;
  }

  const { baseUrl } = readProjectApiConfig(env);
  const url = `${baseUrl}/copilot/sessions/${encodeURIComponent(threadId)}`;
  const response = await fetchImpl(url, {
    method: "DELETE",
    signal
  });

  if (response.ok) {
    return;
  }

  await readJsonResponse(response, "删除 Copilot 对话失败。");
}

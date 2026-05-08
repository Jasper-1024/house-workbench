const COPILOT_THREAD_ID_KEY = "tj-house.copilot.threadId.v1";

function resolveSessionStorage(storageOverride) {
  if (storageOverride) {
    return storageOverride;
  }

  if (typeof window === "undefined" || !window.sessionStorage) {
    return null;
  }

  return window.sessionStorage;
}

function generateThreadId() {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return `copilot:${globalThis.crypto.randomUUID()}`;
  }
  return `copilot:${Date.now()}:${Math.random().toString(16).slice(2)}`;
}

export function readCopilotThreadId({ storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return null;
  }

  const value = sessionStorage.getItem(COPILOT_THREAD_ID_KEY);
  return typeof value === "string" && value.trim().length > 0 ? value.trim() : null;
}

export function ensureCopilotThreadId({ storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return generateThreadId();
  }

  const existing = readCopilotThreadId({ storage: sessionStorage });
  if (existing) {
    return existing;
  }

  const created = generateThreadId();
  sessionStorage.setItem(COPILOT_THREAD_ID_KEY, created);
  return created;
}

export function resetCopilotThreadId({ storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  const nextValue = generateThreadId();

  if (sessionStorage) {
    sessionStorage.setItem(COPILOT_THREAD_ID_KEY, nextValue);
  }

  return nextValue;
}

export function persistCopilotThreadId(threadId, { storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  const normalized = typeof threadId === "string" ? threadId.trim() : String(threadId ?? "").trim();
  if (!normalized) {
    return null;
  }

  if (sessionStorage) {
    sessionStorage.setItem(COPILOT_THREAD_ID_KEY, normalized);
  }

  return normalized;
}

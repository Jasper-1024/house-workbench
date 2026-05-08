const EDIT_LEASE_SESSION_STORAGE_KEY = "tj-house.editLeaseSession.v1";

function resolveSessionStorage(storageOverride) {
  if (storageOverride) {
    return storageOverride;
  }

  if (typeof window === "undefined" || !window.sessionStorage) {
    return null;
  }

  return window.sessionStorage;
}

function generateClientId() {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }

  return `lease-${Math.random().toString(16).slice(2)}-${Date.now().toString(16)}`;
}

function sanitizeLeaseSession(value) {
  if (!value || typeof value !== "object") {
    return null;
  }

  const clientId =
    typeof value.clientId === "string" && value.clientId.trim()
      ? value.clientId.trim()
      : null;
  if (!clientId) {
    return null;
  }

  const leaseToken =
    typeof value.leaseToken === "string" && value.leaseToken.trim()
      ? value.leaseToken.trim()
      : null;
  const renewIntervalSeconds = Number(value.renewIntervalSeconds);

  return {
    clientId,
    leaseToken,
    renewIntervalSeconds: Number.isFinite(renewIntervalSeconds)
      ? renewIntervalSeconds
      : null
  };
}

export function readEditLeaseSession({ storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return null;
  }

  const rawValue = sessionStorage.getItem(EDIT_LEASE_SESSION_STORAGE_KEY);
  if (!rawValue) {
    return null;
  }

  try {
    return sanitizeLeaseSession(JSON.parse(rawValue));
  } catch {
    sessionStorage.removeItem(EDIT_LEASE_SESSION_STORAGE_KEY);
    return null;
  }
}

export function writeEditLeaseSession(value, { storage } = {}) {
  const sessionStorage = resolveSessionStorage(storage);
  if (!sessionStorage) {
    return null;
  }

  const sanitized = sanitizeLeaseSession(value);
  if (!sanitized) {
    sessionStorage.removeItem(EDIT_LEASE_SESSION_STORAGE_KEY);
    return null;
  }

  sessionStorage.setItem(
    EDIT_LEASE_SESSION_STORAGE_KEY,
    JSON.stringify(sanitized)
  );
  return sanitized;
}

export function clearEditLeaseSession({ storage } = {}) {
  resolveSessionStorage(storage)?.removeItem(EDIT_LEASE_SESSION_STORAGE_KEY);
}

export function ensureEditLeaseClientId({ storage } = {}) {
  const existing = readEditLeaseSession({ storage });
  if (existing?.clientId) {
    return existing.clientId;
  }

  const clientId = generateClientId();
  writeEditLeaseSession({ clientId, leaseToken: null }, { storage });
  return clientId;
}

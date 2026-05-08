import { useCallback, useEffect, useRef, useState } from "react";
import {
  ensureEditLeaseClientId,
  readEditLeaseSession,
  writeEditLeaseSession
} from "./editLeaseSession.js";
import { normalizeEditScope } from "./workbenchEditScopes.js";

export function useEditLeaseController({
  acquireEditLeaseMutation,
  env,
  onLeaseLost,
  onMutationError,
  releaseEditLeaseMutation,
  renewEditLeaseMutation,
  selectedProjectId
}) {
  const initialEditLeaseSessionRef = useRef(null);
  if (initialEditLeaseSessionRef.current === null) {
    initialEditLeaseSessionRef.current = readEditLeaseSession();
  }
  const initialEditLeaseSession = initialEditLeaseSessionRef.current;

  const [editLeaseState, setEditLeaseState] = useState(() => ({
    active: false,
    clientId: ensureEditLeaseClientId(),
    leaseToken: initialEditLeaseSession?.leaseToken || null,
    renewIntervalSeconds: initialEditLeaseSession?.renewIntervalSeconds || null
  }));
  const [activeEditScope, setActiveEditScope] = useState(null);
  const editLeaseStateRef = useRef(editLeaseState);
  const activeEditScopeRef = useRef(activeEditScope);
  const selectedProjectIdRef = useRef(selectedProjectId);

  useEffect(() => {
    editLeaseStateRef.current = editLeaseState;
    writeEditLeaseSession({
      clientId: editLeaseState.clientId,
      leaseToken: editLeaseState.leaseToken,
      renewIntervalSeconds: editLeaseState.renewIntervalSeconds
    });
  }, [editLeaseState]);

  useEffect(() => {
    activeEditScopeRef.current = activeEditScope;
  }, [activeEditScope]);

  useEffect(() => {
    selectedProjectIdRef.current = selectedProjectId;
  }, [selectedProjectId]);

  const clearEditLease = useCallback(() => {
    setEditLeaseState((current) => ({
      ...current,
      active: false,
      leaseToken: null,
      renewIntervalSeconds: null
    }));
    setActiveEditScope(null);
  }, []);

  const syncEditLease = useCallback((payload, scope) => {
    setEditLeaseState((current) => ({
      active: Boolean(payload?.active ?? payload?.lease_token),
      clientId: current.clientId,
      leaseToken: payload?.lease_token || null,
      renewIntervalSeconds:
        Number(payload?.renew_interval_seconds) > 0
          ? Number(payload.renew_interval_seconds)
          : current.renewIntervalSeconds
    }));
    setActiveEditScope(normalizeEditScope(scope));
  }, []);

  const acquireLeaseForScope = useCallback(async (scope, projectId) => {
    try {
      const payload = await acquireEditLeaseMutation(
        {
          client_id: editLeaseStateRef.current.clientId,
          editing_project_id: projectId || null
        },
        { env }
      );
      syncEditLease(payload, scope);
      return true;
    } catch (error) {
      onMutationError?.(scope, error);
      return false;
    }
  }, [acquireEditLeaseMutation, env, onMutationError, syncEditLease]);

  const renewLeaseForScope = useCallback(async (scope, projectId) => {
    const currentLease = editLeaseStateRef.current;
    if (!currentLease.leaseToken) {
      return false;
    }

    try {
      const payload = await renewEditLeaseMutation(
        {
          client_id: currentLease.clientId,
          editing_project_id: projectId || null,
          lease_token: currentLease.leaseToken
        },
        { env }
      );
      syncEditLease(payload, scope);
      return true;
    } catch (_error) {
      clearEditLease();
      return false;
    }
  }, [clearEditLease, env, renewEditLeaseMutation, syncEditLease]);

  const releaseActiveLease = useCallback(async () => {
    const currentLease = editLeaseStateRef.current;
    if (!currentLease.leaseToken) {
      clearEditLease();
      return;
    }

    try {
      await releaseEditLeaseMutation(
        {
          client_id: currentLease.clientId,
          lease_token: currentLease.leaseToken
        },
        { env }
      );
    } catch {
      // Let lease expiry handle cleanup if the explicit release cannot be sent.
    } finally {
      clearEditLease();
    }
  }, [clearEditLease, env, releaseEditLeaseMutation]);

  useEffect(() => {
    if (!editLeaseState.active || !editLeaseState.leaseToken || !activeEditScope) {
      return undefined;
    }

    const renewIntervalMs = Math.max(
      Number(editLeaseState.renewIntervalSeconds || 30) * 1000,
      5000
    );
    let cancelled = false;

    const intervalId = window.setInterval(async () => {
      if (cancelled) {
        return;
      }

      const scope = activeEditScopeRef.current;
      const renewed = await renewLeaseForScope(scope, selectedProjectIdRef.current);
      if (renewed) {
        return;
      }

      const lostError = new Error("编辑锁已失效，请重新进入编辑模式。");
      onLeaseLost?.(scope, lostError);
    }, renewIntervalMs);

    return () => {
      cancelled = true;
      window.clearInterval(intervalId);
    };
  }, [
    activeEditScope,
    editLeaseState.active,
    editLeaseState.leaseToken,
    editLeaseState.renewIntervalSeconds,
    onLeaseLost,
    renewLeaseForScope
  ]);

  return {
    acquireLeaseForScope,
    activeEditScope,
    activeEditScopeRef,
    editLeaseState,
    editLeaseStateRef,
    releaseActiveLease,
    renewLeaseForScope
  };
}

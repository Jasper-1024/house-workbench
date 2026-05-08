import { useCallback, useMemo, useSyncExternalStore } from "react";

export function createProjectDetailCacheStore(initialCache = {}) {
  let cache =
    initialCache && typeof initialCache === "object" && !Array.isArray(initialCache)
      ? initialCache
      : {};
  const listeners = new Set();

  const emitChange = () => {
    listeners.forEach((listener) => {
      listener();
    });
  };

  return {
    get(projectId) {
      if (!projectId) {
        return null;
      }
      return cache[projectId] ?? null;
    },
    getSnapshot() {
      return cache;
    },
    has(projectId) {
      return Boolean(projectId && cache[projectId]);
    },
    remove(projectId) {
      if (!projectId || !(projectId in cache)) {
        return false;
      }

      const nextCache = { ...cache };
      delete nextCache[projectId];
      cache = nextCache;
      emitChange();
      return true;
    },
    set(projectDetail) {
      if (!projectDetail?.project_id) {
        return null;
      }

      const currentDetail = cache[projectDetail.project_id] ?? null;
      if (currentDetail === projectDetail) {
        return projectDetail;
      }

      cache = {
        ...cache,
        [projectDetail.project_id]: projectDetail
      };
      emitChange();
      return projectDetail;
    },
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    update(projectId, updater) {
      if (!projectId) {
        return null;
      }

      const currentDetail = cache[projectId] ?? null;
      const nextDetail =
        typeof updater === "function" ? updater(currentDetail) : updater;

      if (!nextDetail || nextDetail === currentDetail) {
        return currentDetail;
      }

      cache = {
        ...cache,
        [projectId]: nextDetail
      };
      emitChange();
      return nextDetail;
    }
  };
}

export function useProjectDetailCache({ loadProjectDetail, env }) {
  const store = useMemo(() => createProjectDetailCacheStore(), []);
  const projectDetailsById = useSyncExternalStore(
    store.subscribe,
    store.getSnapshot,
    store.getSnapshot
  );

  const applyProjectDetailPayload = useCallback(
    (projectDetail) => store.set(projectDetail),
    [store]
  );

  const getProjectDetail = useCallback(
    (projectId) => store.get(projectId),
    [store]
  );

  const hasProjectDetail = useCallback(
    (projectId) => store.has(projectId),
    [store]
  );

  const refreshProjectDetailById = useCallback(
    async (projectId) => {
      const projectDetail = await loadProjectDetail(projectId, { env });
      return store.set(projectDetail);
    },
    [env, loadProjectDetail, store]
  );

  const removeProjectDetailCacheEntry = useCallback(
    (projectId) => {
      store.remove(projectId);
    },
    [store]
  );

  const updateProjectDetail = useCallback(
    (projectId, updater) => store.update(projectId, updater),
    [store]
  );

  const resolveProjectExpectedRevision = useCallback(
    (projectId) => {
      const detail = store.get(projectId);
      const revision = Number(detail?.edit_revision);
      return Number.isFinite(revision) ? revision : null;
    },
    [store]
  );

  const resolveFloorplanExpectedRevision = useCallback(
    (projectId, floorplanId) => {
      if (!projectId || !floorplanId) {
        return null;
      }

      const detail = store.get(projectId);
      const floorplans = Array.isArray(detail?.media?.floorplans)
        ? detail.media.floorplans
        : [];
      const floorplan = floorplans.find((item) => item?.floorplan_id === floorplanId);
      const revision = Number(floorplan?.edit_revision);
      return Number.isFinite(revision) ? revision : null;
    },
    [store]
  );

  return {
    applyProjectDetailPayload,
    getProjectDetail,
    hasProjectDetail,
    projectDetailsById,
    refreshProjectDetailById,
    removeProjectDetailCacheEntry,
    resolveFloorplanExpectedRevision,
    resolveProjectExpectedRevision,
    updateProjectDetail
  };
}

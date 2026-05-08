import { useEffect, useMemo, useRef, useState } from "react";
import { initializeDecisionSceneMap } from "../../lib/amapMap.js";
import { asError } from "../../lib/errors.js";

const SMALL_SET_AUTO_FIT_LIMIT = 6;

function buildUniqueProjectIds(projects) {
  const seenIds = new Set();
  return (Array.isArray(projects) ? projects : []).reduce((projectIds, project) => {
    const projectId = String(project?.project_id || "").trim();
    if (!projectId || seenIds.has(projectId)) {
      return projectIds;
    }
    seenIds.add(projectId);
    projectIds.push(projectId);
    return projectIds;
  }, []);
}

export function DecisionSceneMapPanel({
  candidateProjects = [],
  mapControllerFactory = initializeDecisionSceneMap,
  panelMode = "desktop",
  representedProjects = [],
  sceneId = null,
  onSelectCandidateProject = null
}) {
  const containerRef = useRef(null);
  const controllerRef = useRef(null);
  const candidateProjectsRef = useRef(candidateProjects);
  const onSelectCandidateProjectRef = useRef(onSelectCandidateProject);
  const representedProjectsRef = useRef(representedProjects);
  const viewportPolicyRef = useRef({
    representedSignature: "",
    sceneId: null
  });
  const [mapError, setMapError] = useState(null);

  useEffect(() => {
    candidateProjectsRef.current = candidateProjects;
  }, [candidateProjects]);

  useEffect(() => {
    representedProjectsRef.current = representedProjects;
  }, [representedProjects]);

  useEffect(() => {
    onSelectCandidateProjectRef.current = onSelectCandidateProject;
  }, [onSelectCandidateProject]);

  const representedProjectIds = useMemo(
    () => buildUniqueProjectIds(representedProjects).sort(),
    [representedProjects]
  );
  const representedSignature = useMemo(
    () => representedProjectIds.join("|"),
    [representedProjectIds]
  );
  const hasProjects =
    representedProjects.length > 0 || candidateProjects.length > 0;

  const applyViewportPolicy = () => {
    const controller = controllerRef.current;
    if (!controller) {
      return;
    }

    if (representedProjectIds.length === 0) {
      viewportPolicyRef.current = {
        representedSignature,
        sceneId
      };
      return;
    }

    const sceneChanged = viewportPolicyRef.current.sceneId !== sceneId;
    const representedChanged =
      viewportPolicyRef.current.representedSignature !== representedSignature;

    viewportPolicyRef.current = {
      representedSignature,
      sceneId
    };

    if (sceneChanged) {
      controller.fitProjectIds?.(representedProjectIds);
      return;
    }

    if (
      representedChanged &&
      representedProjectIds.length <= SMALL_SET_AUTO_FIT_LIMIT
    ) {
      controller.fitProjectIds?.(representedProjectIds);
    }
  };

  useEffect(() => {
    if (!containerRef.current) {
      return undefined;
    }

    let cancelled = false;
    setMapError(null);

    Promise.resolve(
      mapControllerFactory({
        candidateProjects: candidateProjectsRef.current,
        container: containerRef.current,
        onSelectProject: (project) => {
          if (project?.marker_state !== "candidate") {
            return;
          }
          onSelectCandidateProjectRef.current?.(project);
        },
        representedProjects: representedProjectsRef.current
      })
    )
      .then((controller) => {
        if (cancelled) {
          controller?.destroy?.();
          return;
        }
        controllerRef.current = controller;
        controllerRef.current?.setProjectGroups?.({
          candidateProjects: candidateProjectsRef.current,
          representedProjects: representedProjectsRef.current
        });
        applyViewportPolicy();
      })
      .catch((error) => {
        if (!cancelled) {
          setMapError(asError(error).message);
        }
      });

    return () => {
      cancelled = true;
      controllerRef.current?.destroy?.();
      controllerRef.current = null;
    };
  }, [mapControllerFactory]);

  useEffect(() => {
    controllerRef.current?.setProjectGroups?.({
      candidateProjects,
      representedProjects
    });
    applyViewportPolicy();
  }, [candidateProjects, representedProjects, representedSignature, sceneId]);

  return (
    <div className={`scene-map-panel scene-map-panel--${panelMode}`}>
      <div className="scene-map-panel__surface">
        <div className="scene-map-panel__canvas" ref={containerRef} />
        {!hasProjects || mapError ? (
          <div className="scene-map-panel__overlay" role="status">
            <strong>{mapError ? "地图暂不可用" : "当前没有可显示的项目点"}</strong>
            <p>
              {mapError || "回到项目调整筛选，或者先往当前场景里加入户型。"}
            </p>
          </div>
        ) : null}
      </div>
    </div>
  );
}

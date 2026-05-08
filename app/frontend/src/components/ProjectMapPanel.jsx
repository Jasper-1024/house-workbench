import { useEffect, useRef } from "react";
import { initializeProjectMap } from "../lib/amapMap.js";
import { asError } from "../lib/errors.js";

export function ProjectMapPanel({
  activeDistrict = null,
  blockedDetail = "修复上方错误后，地图会在这里初始化。",
  blockedTitle = "等待数据通过校验",
  children = null,
  editorState = null,
  initialViewport = null,
  initializationEnabled = true,
  labelFields = [],
  mapControllerFactory = initializeProjectMap,
  projectCreationEnabled = false,
  onEditDraftPointChange = null,
  onControllerReady = null,
  onMapError,
  onPoiSearchResultsChange = null,
  poiSearchCity = null,
  poiSearchCityLimit = false,
  onRequestCreateProject = null,
  onSelectPoiSearchResult = null,
  onSelectProjectBuilding = null,
  onSelectProject,
  onViewportChange = null,
  panelMode = "desktop",
  poiSearchState = null,
  projects,
  restoreSelectedProjectWithoutFocus = false,
  selectedProjectData = null,
  selectedProjectFocusKey = null,
  selectedProjectId,
  showProjectBuildings = true,
  showProjectBoundaries = false
}) {
  const containerRef = useRef(null);
  const controllerRef = useRef(null);
  const activeDistrictRef = useRef(activeDistrict);
  const editorStateRef = useRef(editorState);
  const onControllerReadyRef = useRef(onControllerReady);
  const onEditDraftPointChangeRef = useRef(onEditDraftPointChange);
  const onPoiSearchResultsChangeRef = useRef(onPoiSearchResultsChange);
  const onRequestCreateProjectRef = useRef(onRequestCreateProject);
  const onSelectPoiSearchResultRef = useRef(onSelectPoiSearchResult);
  const onSelectProjectBuildingRef = useRef(onSelectProjectBuilding);
  const onSelectProjectRef = useRef(onSelectProject);
  const onViewportChangeRef = useRef(onViewportChange);
  const poiSearchStateRef = useRef(poiSearchState);
  const projectsRef = useRef(projects);
  const projectCreationEnabledRef = useRef(projectCreationEnabled);
  const selectedProjectIdRef = useRef(selectedProjectId);
  const restoredSelectionFocusConsumedRef = useRef(
    !restoreSelectedProjectWithoutFocus
  );
  const selectedProjectDataRef = useRef(selectedProjectData);
  const showProjectBuildingsRef = useRef(showProjectBuildings);
  const showProjectBoundariesRef = useRef(showProjectBoundaries);

  useEffect(() => {
    onSelectProjectRef.current = onSelectProject;
  }, [onSelectProject]);

  useEffect(() => {
    onEditDraftPointChangeRef.current = onEditDraftPointChange;
  }, [onEditDraftPointChange]);

  useEffect(() => {
    onControllerReadyRef.current = onControllerReady;
  }, [onControllerReady]);

  useEffect(() => {
    onPoiSearchResultsChangeRef.current = onPoiSearchResultsChange;
  }, [onPoiSearchResultsChange]);

  useEffect(() => {
    onRequestCreateProjectRef.current = onRequestCreateProject;
  }, [onRequestCreateProject]);

  useEffect(() => {
    onSelectPoiSearchResultRef.current = onSelectPoiSearchResult;
  }, [onSelectPoiSearchResult]);

  useEffect(() => {
    onSelectProjectBuildingRef.current = onSelectProjectBuilding;
  }, [onSelectProjectBuilding]);

  useEffect(() => {
    onViewportChangeRef.current = onViewportChange;
  }, [onViewportChange]);

  useEffect(() => {
    activeDistrictRef.current = activeDistrict;
  }, [activeDistrict]);

  useEffect(() => {
    poiSearchStateRef.current = poiSearchState;
  }, [poiSearchState]);

  useEffect(() => {
    projectsRef.current = projects;
  }, [projects]);

  useEffect(() => {
    editorStateRef.current = editorState;
  }, [editorState]);

  useEffect(() => {
    showProjectBuildingsRef.current = showProjectBuildings;
  }, [showProjectBuildings]);

  useEffect(() => {
    showProjectBoundariesRef.current = showProjectBoundaries;
  }, [showProjectBoundaries]);

  useEffect(() => {
    projectCreationEnabledRef.current = projectCreationEnabled;
  }, [projectCreationEnabled]);

  useEffect(() => {
    selectedProjectIdRef.current = selectedProjectId;
  }, [selectedProjectId]);

  useEffect(() => {
    selectedProjectDataRef.current = selectedProjectData;
  }, [selectedProjectData]);

  useEffect(() => {
    if (!restoreSelectedProjectWithoutFocus) {
      restoredSelectionFocusConsumedRef.current = true;
      return;
    }

    restoredSelectionFocusConsumedRef.current = false;
  }, [restoreSelectedProjectWithoutFocus]);

  const applySelectedProjectToController = (controller, projectId) => {
    if (!controller?.setSelectedProject) {
      return;
    }

    if (!projectId) {
      controller.setSelectedProject(null);
      return;
    }

    if (!restoredSelectionFocusConsumedRef.current) {
      restoredSelectionFocusConsumedRef.current = true;
      controller.setSelectedProject(projectId, {
        focus: false
      });
      return;
    }

    controller.setSelectedProject(projectId);
  };

  useEffect(() => {
    if (!initializationEnabled || !containerRef.current) {
      return undefined;
    }

    let cancelled = false;
    onMapError?.(null);
    const bindController = (controller) => {
      if (cancelled) {
        controller?.destroy?.();
        return;
      }

      controllerRef.current = controller;
      onControllerReadyRef.current?.(controllerRef.current);

      controllerRef.current?.setProjects?.(projectsRef.current);
      if (selectedProjectDataRef.current) {
        controllerRef.current?.upsertProject?.(selectedProjectDataRef.current);
      }
      applySelectedProjectToController(
        controllerRef.current,
        selectedProjectIdRef.current
      );
      controllerRef.current?.setDistrictBoundary?.(activeDistrictRef.current);
      controllerRef.current?.setProjectBoundaryVisibility?.(
        showProjectBoundariesRef.current
      );
      controllerRef.current?.setProjectBuildingVisibility?.(
        showProjectBuildingsRef.current
      );
      controllerRef.current?.setProjectCreationEnabled?.(
        projectCreationEnabledRef.current
      );
      controllerRef.current?.setEditorState?.(editorStateRef.current);
      controllerRef.current?.setPoiSearchState?.(poiSearchStateRef.current);
    };

    try {
      const controllerOrPromise = mapControllerFactory({
        activeDistrict,
        container: containerRef.current,
        labelFields,
        onSelectProject: (project) => {
          onSelectProjectRef.current?.(project);
        },
        onEditDraftPointChange: (point) => {
          onEditDraftPointChangeRef.current?.(point);
        },
        onPoiSearchResultsChange: (nextState) => {
          onPoiSearchResultsChangeRef.current?.(nextState);
        },
        onRequestCreateProject: (payload) => {
          onRequestCreateProjectRef.current?.(payload);
        },
        onSelectPoiSearchResult: (result) => {
          onSelectPoiSearchResultRef.current?.(result);
        },
        onSelectProjectBuilding: (building, project) => {
          onSelectProjectBuildingRef.current?.(building, project);
        },
        onViewportChange: (viewport) => {
          onViewportChangeRef.current?.(viewport);
        },
        initialViewport,
        poiSearchCity,
        poiSearchCityLimit,
        projects,
        showProjectBuildings,
        showProjectBoundaries
      });

      if (controllerOrPromise && typeof controllerOrPromise.then === "function") {
        controllerOrPromise
          .then(bindController)
          .catch((error) => {
            if (!cancelled) {
              onMapError?.(asError(error));
            }
          });
      } else {
        bindController(controllerOrPromise);
      }
    } catch (error) {
      if (!cancelled) {
        onMapError?.(asError(error));
      }
    }

    return () => {
      cancelled = true;
      controllerRef.current?.destroy?.();
      controllerRef.current = null;
      onControllerReadyRef.current?.(null);
    };
  }, [
    initializationEnabled,
    mapControllerFactory,
    onMapError,
    poiSearchCity,
    poiSearchCityLimit,
  ]);

  useEffect(() => {
    controllerRef.current?.setProjects?.(projects);
    if (selectedProjectData) {
      controllerRef.current?.upsertProject?.(selectedProjectData);
    }
  }, [projects]);

  useEffect(() => {
    applySelectedProjectToController(controllerRef.current, selectedProjectId ?? null);
  }, [selectedProjectId]);

  useEffect(() => {
    if (!selectedProjectId || selectedProjectFocusKey === null) {
      return;
    }

    controllerRef.current?.setSelectedProject?.(selectedProjectId, {
      focus: true
    });
  }, [selectedProjectFocusKey, selectedProjectId]);

  useEffect(() => {
    controllerRef.current?.setLabelFields?.(labelFields);
  }, [labelFields]);

  useEffect(() => {
    controllerRef.current?.setDistrictBoundary?.(activeDistrict);
  }, [activeDistrict]);

  useEffect(() => {
    controllerRef.current?.setProjectBuildingVisibility?.(showProjectBuildings);
  }, [showProjectBuildings]);

  useEffect(() => {
    controllerRef.current?.setProjectBoundaryVisibility?.(showProjectBoundaries);
  }, [showProjectBoundaries]);

  useEffect(() => {
    controllerRef.current?.setProjectCreationEnabled?.(projectCreationEnabled);
  }, [projectCreationEnabled]);

  useEffect(() => {
    controllerRef.current?.setEditorState?.(editorState);
  }, [editorState]);

  useEffect(() => {
    controllerRef.current?.setPoiSearchState?.(poiSearchState);
  }, [poiSearchState]);

  useEffect(() => {
    controllerRef.current?.upsertProject?.(selectedProjectData);
  }, [selectedProjectData]);

  const shouldShowOverlay = !initializationEnabled;

  return (
    <section className={`map-panel map-panel--${panelMode}`}>
      <div className="map-surface">
        <div className="map-canvas" ref={containerRef} />
        {shouldShowOverlay ? (
          <div className="map-overlay">
            <strong>{blockedTitle}</strong>
            <p>{blockedDetail}</p>
          </div>
        ) : null}
        {children}
      </div>
    </section>
  );
}

import { ActiveFilterChips } from "./ActiveFilterChips.jsx";
import { BuildingSalesOverlay } from "./BuildingSalesOverlay.jsx";
import { MapPoiResultsList } from "./MapPoiResultsList.jsx";
import { MapLabelFieldBar } from "./MapLabelFieldBar.jsx";
import { ProjectDetailCard } from "./ProjectDetailCard.jsx";
import { ProjectFilterBar } from "./ProjectFilterBar.jsx";
import { ProjectMapPanel } from "./ProjectMapPanel.jsx";
import { ProjectResultsList } from "./ProjectResultsList.jsx";
import {
  DEFAULT_PROJECT_FILTERS,
  clearProjectFilter
} from "../lib/projectWorkbench.js";
import { toggleMapLabelField } from "../lib/projectMapLabels.js";

export function BrowseWorkbenchMain({
  activeBuildingSalesEditor = null,
  activeDistrict = null,
  activeEditorState = null,
  activeFilterChips = [],
  activeFloorplanEditor = null,
  activeProjectEditor = null,
  blockedDetail,
  blockedTitle,
  detailLoadState,
  desktopResultsCollapsed = false,
  filteredProjectCount = 0,
  filteredProjects = [],
  filteredResultProjects = [],
  filterOptions,
  filters,
  floorplanOpenRequest = null,
  initializationEnabled = true,
  isMobileViewport = false,
  isPoiSearchActive = false,
  labelFields = [],
  mapControllerFactory,
  mapViewport = null,
  mobileSheet,
  mobileSheetCollapsedMeasureRef = null,
  mobileSheetCurrentHeight = 0,
  mobileSheetMode = "results",
  mobileSheetSnapState = "expanded",
  onCloseBuildingSalesOverlay,
  onCloseProjectDetail,
  onControllerReady,
  onEditDraftPointChange,
  onFloorplanOpenRequestHandled,
  onMapError,
  onPoiSearchResultsChange,
  onRefreshSelectedProjectDetail,
  onRequestCreateProject,
  onReturnToBuildingSales,
  onSelectBuildingRoom,
  onSelectPoiSearchResult,
  onSelectProject,
  onSelectProjectBuilding,
  onToggleDesktopResultsCollapsed,
  onViewportChange,
  panelMode = "desktop",
  poiSearchCity = null,
  poiSearchCityLimit = false,
  poiSearchScopeLabel = null,
  poiSearchState,
  projectCreationEnabled = false,
  projectsTotalCount = 0,
  renderCollapsedMobileSheetFooter,
  renderMobileSearchBar,
  renderMobileSheetTabs,
  restoreSelectedProjectWithoutFocus = false,
  selectedBuildingId = null,
  selectedProject = null,
  selectedProjectData = null,
  selectedProjectFocusKey = null,
  selectedProjectId = null,
  selectedProjectIsLocalDraft = false,
  setDesktopResultsCollapsed,
  setFilters,
  setMapLabelFields,
  setShowDistrictBoundary,
  setShowProjectBoundary,
  setShowProjectBuildings,
  showDistrictBoundary = false,
  showProjectBoundary = false,
  showProjectBuildings = false
}) {
  return (
    <main className={`workspace workspace--${panelMode}`}>
      <ProjectMapPanel
        activeDistrict={activeDistrict}
        blockedDetail={blockedDetail}
        blockedTitle={blockedTitle}
        editorState={activeEditorState}
        initialViewport={mapViewport}
        initializationEnabled={initializationEnabled}
        labelFields={labelFields}
        mapControllerFactory={mapControllerFactory}
        onControllerReady={onControllerReady}
        onEditDraftPointChange={onEditDraftPointChange}
        onMapError={onMapError}
        onPoiSearchResultsChange={onPoiSearchResultsChange}
        onRequestCreateProject={onRequestCreateProject}
        onSelectPoiSearchResult={onSelectPoiSearchResult}
        onSelectProject={onSelectProject}
        onSelectProjectBuilding={onSelectProjectBuilding}
        onViewportChange={onViewportChange}
        panelMode={panelMode}
        poiSearchCity={poiSearchCity}
        poiSearchCityLimit={poiSearchCityLimit}
        poiSearchState={poiSearchState}
        projectCreationEnabled={projectCreationEnabled}
        projects={filteredProjects}
        restoreSelectedProjectWithoutFocus={restoreSelectedProjectWithoutFocus}
        selectedProjectData={selectedProjectData}
        selectedProjectFocusKey={selectedProjectFocusKey}
        selectedProjectId={selectedProjectId}
        showProjectBoundaries={showProjectBoundary}
        showProjectBuildings={showProjectBuildings}
      >
        {isMobileViewport ? (
          <>
            <div
              aria-label="手机底部工作台"
              className={`mobile-sheet mobile-sheet--${mobileSheetSnapState}${
                mobileSheet.dragging ? " is-dragging" : ""
              }`}
              ref={mobileSheet.sheetRef}
              style={{
                height: `${mobileSheetCurrentHeight}px`
              }}
            >
              <div
                aria-label="拖动手机底部工作台"
                className="mobile-sheet__drag-zone"
                {...mobileSheet.dragZoneProps}
              >
                <div className="mobile-sheet__handle" aria-hidden="true" />
                {mobileSheetMode === "detail" && selectedProject ? null : (
                  <div className="mobile-sheet__header">
                    <div className="mobile-sheet__headline">
                      <p className="eyebrow">Mobile Workbench</p>
                      <strong>
                        {isPoiSearchActive
                          ? `${poiSearchState.results.length} 个地图结果`
                          : `${filteredProjects.length} 个命中项目`}
                      </strong>
                    </div>
                  </div>
                )}
              </div>

              <div className="mobile-sheet__body" {...mobileSheet.bodyProps}>
                {mobileSheetMode === "results" ? (
                  <div className="mobile-sheet__results">
                    <ProjectFilterBar
                      filterOptions={filterOptions}
                      filters={filters}
                      onChangeFilter={(key, value) => {
                        setFilters((current) => ({
                          ...current,
                          [key]: value
                        }));
                      }}
                      onResetFilters={() => {
                        setFilters(DEFAULT_PROJECT_FILTERS);
                      }}
                    />

                    <ActiveFilterChips
                      chips={activeFilterChips}
                      onClearAll={() => {
                        setFilters(DEFAULT_PROJECT_FILTERS);
                      }}
                      onRemoveChip={(chipKey) => {
                        setFilters((current) => clearProjectFilter(current, chipKey));
                      }}
                    />

                    <MapLabelFieldBar
                      labelFields={labelFields}
                      onToggleDistrictBoundary={() => {
                        setShowDistrictBoundary((current) => !current);
                      }}
                      onToggleField={(fieldKey) => {
                        setMapLabelFields((current) =>
                          toggleMapLabelField(current, fieldKey)
                        );
                      }}
                      onToggleProjectBoundary={() => {
                        setShowProjectBoundary((current) => !current);
                      }}
                      onToggleProjectBuilding={() => {
                        setShowProjectBuildings((current) => !current);
                      }}
                      showDistrictBoundary={showDistrictBoundary}
                      showProjectBoundary={showProjectBoundary}
                      showProjectBuilding={showProjectBuildings}
                    />

                    {isPoiSearchActive ? (
                      <MapPoiResultsList
                        activeQuery={poiSearchState.activeQuery}
                        error={poiSearchState.error}
                        loading={poiSearchState.loading}
                        onSelectResult={onSelectPoiSearchResult}
                        results={poiSearchState.results}
                        scopeLabel={poiSearchScopeLabel}
                        scopeLimited={poiSearchCityLimit}
                        selectedResultId={poiSearchState.selectedResultId}
                      />
                    ) : (
                      <ProjectResultsList
                        onSelectProject={onSelectProject}
                        projects={filteredResultProjects}
                        selectedProjectId={selectedProjectId}
                        totalCount={projectsTotalCount}
                      />
                    )}
                  </div>
                ) : selectedProject ? (
                  <ProjectDetailCard
                    detailError={detailLoadState.error}
                    detailLoading={detailLoadState.loading}
                    floorplanEditor={activeFloorplanEditor}
                    floorplanOpenRequest={floorplanOpenRequest}
                    onClose={onCloseProjectDetail}
                    onFloorplanOpenRequestHandled={onFloorplanOpenRequestHandled}
                    onRefreshProjectDetail={onRefreshSelectedProjectDetail}
                    onReturnToBuildingSales={onReturnToBuildingSales}
                    panelMode="mobile"
                    project={selectedProject}
                    projectCount={filteredProjectCount}
                    projectEditor={activeProjectEditor}
                  />
                ) : (
                  <section className="detail-card detail-card--placeholder">
                    <p className="detail-card__eyebrow">等待选择</p>
                    <h2>先从地图或结果里选一个项目</h2>
                    <p className="detail-card__body">
                      当前还没有选中项目，先回到结果模式再继续查看详情。
                    </p>
                  </section>
                )}
              </div>

              {mobileSheetSnapState !== "collapsed" && mobileSheetMode === "results"
                ? renderMobileSearchBar()
                : null}

              <div
                aria-label="手机工作台底部栏"
                className="mobile-sheet__footer"
                {...mobileSheet.footerProps}
              >
                {mobileSheetSnapState === "collapsed"
                  ? renderCollapsedMobileSheetFooter()
                  : renderMobileSheetTabs()}
              </div>
            </div>
            <div
              aria-hidden="true"
              className="mobile-sheet mobile-sheet--collapsed mobile-sheet--measure"
              ref={mobileSheetCollapsedMeasureRef}
            >
              <div className="mobile-sheet__drag-zone">
                <div className="mobile-sheet__handle" aria-hidden="true" />
              </div>
              <div className="mobile-sheet__footer">
                {renderCollapsedMobileSheetFooter()}
              </div>
            </div>
          </>
        ) : (
          <div className="map-stage__overlay">
            <div
              className={`map-stage__panel map-stage__panel--results${
                desktopResultsCollapsed ? " map-stage__panel--results-collapsed" : ""
              }${
                (isPoiSearchActive ? poiSearchState.results.length : filteredProjects.length) === 1
                  ? " map-stage__panel--results-compact"
                  : ""
              }`}
            >
              {isPoiSearchActive ? (
                <MapPoiResultsList
                  activeQuery={poiSearchState.activeQuery}
                  collapsed={desktopResultsCollapsed}
                  collapsible
                  error={poiSearchState.error}
                  loading={poiSearchState.loading}
                  onSelectResult={onSelectPoiSearchResult}
                  onToggleCollapsed={onToggleDesktopResultsCollapsed}
                  results={poiSearchState.results}
                  scopeLabel={poiSearchScopeLabel}
                  scopeLimited={poiSearchCityLimit}
                  selectedResultId={poiSearchState.selectedResultId}
                />
              ) : (
                <ProjectResultsList
                  collapsed={desktopResultsCollapsed}
                  collapsible
                  onSelectProject={onSelectProject}
                  onToggleCollapsed={onToggleDesktopResultsCollapsed}
                  projects={filteredResultProjects}
                  selectedProjectId={selectedProjectId}
                  totalCount={projectsTotalCount}
                />
              )}
            </div>

            {selectedProject ? (
              <div className="map-stage__panel map-stage__panel--detail">
                <ProjectDetailCard
                  detailError={detailLoadState.error}
                  detailLoading={detailLoadState.loading}
                  floorplanEditor={activeFloorplanEditor}
                  floorplanOpenRequest={floorplanOpenRequest}
                  onClose={onCloseProjectDetail}
                  onFloorplanOpenRequestHandled={onFloorplanOpenRequestHandled}
                  onRefreshProjectDetail={onRefreshSelectedProjectDetail}
                  onReturnToBuildingSales={onReturnToBuildingSales}
                  panelMode="desktop"
                  project={selectedProject}
                  projectCount={filteredProjectCount}
                  projectEditor={activeProjectEditor}
                />
              </div>
            ) : null}
          </div>
        )}
        <BuildingSalesOverlay
          compactViewport={isMobileViewport}
          editor={activeBuildingSalesEditor}
          onClose={onCloseBuildingSalesOverlay}
          onSelectBuilding={onSelectProjectBuilding}
          onSelectRoom={onSelectBuildingRoom}
          project={selectedProject}
          selectedBuildingId={selectedBuildingId}
        />
      </ProjectMapPanel>
    </main>
  );
}

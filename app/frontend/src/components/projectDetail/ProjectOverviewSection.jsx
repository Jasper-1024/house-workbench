export function ProjectOverviewSection({
  activeBoundaryToolMode,
  boundaryDraftPartCount,
  boundaryPartCount,
  buildingPointDrafts,
  canEditProjectBoundaries,
  canEditProjectCoordinates,
  coordinateInputs,
  deleteSelectedBoundaryLabel,
  detailError,
  detailLoading,
  editInputsDisabled,
  handleCoordinateInputChange,
  isEditing,
  project,
  projectEditor,
  projectMetroSummary,
  projectSalesHeadline,
  renderMetroEditor,
  renderProjectField,
  renderValue,
  selectedBoundaryPartIndex,
  toggleBoundaryTool
}) {
  return (
    <>
      {detailLoading ? <p className="detail-card__hint">正在从后端读取完整详情…</p> : null}
      {detailError ? (
        <p className="detail-card__hint detail-card__hint--danger">
          {detailError.message}
        </p>
      ) : null}
      {projectEditor?.error ? (
        <p className="detail-card__hint detail-card__hint--danger">
          {projectEditor.error.message}
        </p>
      ) : null}
      {isEditing ? (
        <dl className="detail-grid detail-grid--single detail-grid--priority">
          <div>
            <dt>地铁</dt>
            <dd>{renderMetroEditor()}</dd>
          </div>
        </dl>
      ) : null}
      {isEditing ? (
        <div className="detail-card__edit-banner" role="status">
          <strong>编辑模式</strong>
          {canEditProjectBoundaries ? (
            <>
              <p>
                当前修改只会暂存在本页。主点和范围候选都直接在地图上操作，点击“保存”后才会写入本地 SQLite。支持
                ` Esc ` 退出当前范围工具，` Ctrl+Z / Cmd+Z ` 撤销最近一次草稿改动。
              </p>
              <div className="detail-card__edit-toolbar" aria-label="边界编辑工具" role="group">
                <button
                  className={`detail-card__tool-button${
                    activeBoundaryToolMode === "draw" ? " is-active" : ""
                  }`}
                  disabled={editInputsDisabled}
                  onClick={() => {
                    toggleBoundaryTool("draw");
                  }}
                  type="button"
                >
                  {activeBoundaryToolMode === "draw" ? "绘制中（按 Esc 结束）" : "新增范围块"}
                </button>
                <button
                  className={`detail-card__tool-button${
                    activeBoundaryToolMode === "edit_vertices" ? " is-active" : ""
                  }`}
                  disabled={editInputsDisabled || boundaryPartCount === 0}
                  onClick={() => {
                    toggleBoundaryTool("edit_vertices");
                  }}
                  type="button"
                >
                  {activeBoundaryToolMode === "edit_vertices"
                    ? "顶点编辑中（按 Esc 结束）"
                    : "编辑顶点"}
                </button>
                <button
                  className={`detail-card__tool-button${
                    activeBoundaryToolMode === "translate" ? " is-active" : ""
                  }`}
                  disabled={editInputsDisabled || boundaryPartCount === 0}
                  onClick={() => {
                    toggleBoundaryTool("translate");
                  }}
                  type="button"
                >
                  {activeBoundaryToolMode === "translate"
                    ? "平移中（按 Esc 结束）"
                    : "整体平移"}
                </button>
                <button
                  className="detail-card__tool-button detail-card__tool-button--danger"
                  disabled={editInputsDisabled || !projectEditor?.canDeleteSelectedBoundary}
                  onClick={() => {
                    projectEditor?.onDeleteSelectedBoundary?.();
                  }}
                  type="button"
                >
                  {deleteSelectedBoundaryLabel
                    ? `删除${deleteSelectedBoundaryLabel}`
                    : "删除选中"}
                </button>
                {activeBoundaryToolMode ? (
                  <button
                    className="detail-card__tool-button"
                    disabled={editInputsDisabled}
                    onClick={() => {
                      projectEditor?.onStopBoundaryTool?.();
                    }}
                    type="button"
                  >
                    停止工具
                  </button>
                ) : null}
              </div>
              <p className="detail-card__edit-meta">
                {boundaryDraftPartCount > 0
                  ? `当前范围块 ${Math.min(selectedBoundaryPartIndex + 1, boundaryDraftPartCount)} / ${boundaryDraftPartCount}。点击地图上的主范围切换块，点击候选范围可选中并删除。`
                  : "当前还没有本地范围草稿。点击“新增范围块”后可直接在地图上绘制。"}
              </p>
            </>
          ) : (
            <p>
              当前修改只会暂存在本页。可直接编辑文字字段，并通过地图拖动主点或输入 `GCJ-02` 坐标进行校正；点击“保存”后才会写入本地 SQLite。
            </p>
          )}
        </div>
      ) : null}
      {isEditing && canEditProjectCoordinates ? (
        <>
          <div className="detail-card__point-editor" aria-label="主点坐标编辑">
            <div className="detail-card__point-editor-field">
              <span className="detail-card__point-editor-label">主点经度 (GCJ-02)</span>
              <input
                aria-label="编辑主点经度 GCJ-02"
                className="detail-card__input detail-card__input--coordinate"
                disabled={editInputsDisabled}
                inputMode="decimal"
                onChange={(event) => {
                  handleCoordinateInputChange("longitude_gcj02", event.target.value);
                }}
                type="text"
                value={coordinateInputs.longitude_gcj02}
              />
            </div>
            <div className="detail-card__point-editor-field">
              <span className="detail-card__point-editor-label">主点纬度 (GCJ-02)</span>
              <input
                aria-label="编辑主点纬度 GCJ-02"
                className="detail-card__input detail-card__input--coordinate"
                disabled={editInputsDisabled}
                inputMode="decimal"
                onChange={(event) => {
                  handleCoordinateInputChange("latitude_gcj02", event.target.value);
                }}
                type="text"
                value={coordinateInputs.latitude_gcj02}
              />
            </div>
          </div>

          <section className="detail-card__building-editor" aria-label="楼栋点位编辑">
            <div className="detail-card__building-editor-header">
              <div>
                <strong>楼栋点位</strong>
                <p className="detail-card__edit-meta">
                  可先新增一个楼栋点，再直接在地图上拖到对应位置；这里负责改楼号，并删除未保存的新楼栋。
                </p>
              </div>
              {typeof projectEditor?.onAddBuildingPointDraft === "function" ? (
                <button
                  aria-label="新增楼栋"
                  className="detail-card__tool-button"
                  disabled={editInputsDisabled}
                  onClick={() => {
                    projectEditor.onAddBuildingPointDraft?.();
                  }}
                  type="button"
                >
                  新增楼栋
                </button>
              ) : null}
            </div>

            {buildingPointDrafts.length > 0 ? (
              <div className="detail-card__building-draft-list">
                {buildingPointDrafts.map((buildingDraft, index) => (
                  <div
                    className={`detail-card__building-draft-row${
                      buildingDraft.isNew ? " is-new" : ""
                    }`}
                    key={buildingDraft.building_id || `building-draft-${index}`}
                  >
                    <div className="detail-card__building-draft-main">
                      <span className="detail-card__building-draft-label">楼栋名称</span>
                      <input
                        aria-label="编辑楼栋名称"
                        className="detail-card__input"
                        disabled={editInputsDisabled}
                        onChange={(event) => {
                          projectEditor?.onChangeBuildingNameDraft?.(
                            buildingDraft.building_id,
                            event.target.value
                          );
                        }}
                        type="text"
                        value={buildingDraft.building_name ?? ""}
                      />
                    </div>
                    <p className="detail-card__building-draft-meta">
                      {buildingDraft.isNew
                        ? "新建楼栋，位置可继续在地图上拖动校正。"
                        : buildingDraft.uses_fallback
                          ? "当前位置是自动补点，可继续在地图上拖动校正。"
                          : "当前楼栋点可直接在地图上拖动校正。"}
                    </p>
                    {buildingDraft.isNew ? (
                      <button
                        aria-label={`删除楼栋 ${buildingDraft.building_name || index + 1}`}
                        className="detail-card__tool-button detail-card__tool-button--danger"
                        disabled={editInputsDisabled}
                        onClick={() => {
                          projectEditor?.onDeleteBuildingPointDraft?.(
                            buildingDraft.building_id
                          );
                        }}
                        type="button"
                      >
                        删除
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <p className="detail-card__edit-meta">
                当前还没有楼栋草稿，点击“新增楼栋”后会先在小区范围内补一个点。
              </p>
            )}
          </section>
        </>
      ) : null}

      <dl className="detail-grid">
        <div>
          <dt>单价</dt>
          <dd>{renderProjectField("price_unit_text", "编辑单价摘要", project.price_unit_text)}</dd>
        </div>
        <div>
          <dt>成交率</dt>
          <dd>{projectSalesHeadline}</dd>
        </div>
        <div>
          <dt>交付</dt>
          <dd>{renderProjectField("finish_date", "编辑交付时间", project.finish_date || project.finish_year)}</dd>
        </div>
        {!isEditing ? (
          <div>
            <dt>地铁</dt>
            <dd>{renderValue(projectMetroSummary, "")}</dd>
          </div>
        ) : null}
      </dl>
    </>
  );
}

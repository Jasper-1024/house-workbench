function formatSceneTime(value) {
  if (!value) {
    return "刚刚";
  }

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) {
    return String(value);
  }

  return date.toLocaleString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    month: "numeric",
    day: "numeric"
  });
}

export function DecisionSceneToolbarCard({
  active = false,
  canRedo = false,
  canUndo = false,
  isBusy = false,
  layoutMode = "table",
  mutationError = null,
  mutationLabel = "",
  onAddMember = null,
  onCopyScene = null,
  onDeleteScene = null,
  onExportScene = null,
  onRedo = null,
  onSceneNameChange = null,
  onSaveSceneName = null,
  onSetLayoutMode = null,
  onSetTableOrientation = null,
  onUndo = null,
  sceneMemberCount = 0,
  sceneName = "",
  sceneUpdatedAt = null,
  tableOrientation = "members-columns",
  variant = "desktop"
}) {
  const disableActions = !active || isBusy;

  return (
    <div
      className={`scene-toolbar-card scene-toolbar-card--${variant}${
        active ? "" : " is-empty"
      }`}
    >
      {active ? (
        <>
          <div className="scene-toolbar-card__layout">
            <section className="scene-toolbar-card__group scene-toolbar-card__group--info">
              <div className="scene-toolbar-card__row scene-toolbar-card__row--primary">
                <label className="scene-toolbar-card__inline-field scene-toolbar-card__inline-field--name">
                  <span>场景</span>
                  <input
                    aria-label="决策场景名称"
                    className="detail-card__input"
                    onBlur={() => {
                      onSaveSceneName?.();
                    }}
                    onChange={(event) => {
                      onSceneNameChange?.(event.target.value);
                    }}
                    type="text"
                    value={sceneName}
                  />
                </label>
                <div className="scene-toolbar-card__meta">
                  <span>{sceneMemberCount} 个户型</span>
                  <span>更新 {formatSceneTime(sceneUpdatedAt)}</span>
                </div>
              </div>

            </section>

            <section className="scene-toolbar-card__group scene-toolbar-card__group--views">
              <span className="scene-toolbar-card__group-title">视图</span>
              <div className="scene-toolbar-card__controls">
                <div className="scene-segmented" role="group" aria-label="主视图切换">
                  <button
                    aria-pressed={layoutMode === "table"}
                    className={`scene-segmented__button${
                      layoutMode === "table" ? " is-active" : ""
                    }`}
                    onClick={() => {
                      onSetLayoutMode?.("table");
                    }}
                    type="button"
                  >
                    表格
                  </button>
                  <button
                    aria-pressed={layoutMode === "map"}
                    className={`scene-segmented__button${
                      layoutMode === "map" ? " is-active" : ""
                    }`}
                    onClick={() => {
                      onSetLayoutMode?.("map");
                    }}
                    type="button"
                  >
                    地图
                  </button>
                </div>

                <div className="scene-segmented" role="group" aria-label="矩阵方向切换">
                  <button
                    aria-pressed={tableOrientation === "members-columns"}
                    className={`scene-segmented__button${
                      tableOrientation === "members-columns" ? " is-active" : ""
                    }`}
                    disabled={layoutMode !== "table"}
                    onClick={() => {
                      onSetTableOrientation?.("members-columns");
                    }}
                    type="button"
                  >
                    户型为列
                  </button>
                  <button
                    aria-pressed={tableOrientation === "members-rows"}
                    className={`scene-segmented__button${
                      tableOrientation === "members-rows" ? " is-active" : ""
                    }`}
                    disabled={layoutMode !== "table"}
                    onClick={() => {
                      onSetTableOrientation?.("members-rows");
                    }}
                    type="button"
                  >
                    户型为行
                  </button>
                </div>
              </div>
            </section>

            <section className="scene-toolbar-card__group scene-toolbar-card__group--actions">
              <div className="scene-toolbar-card__actions" aria-label="场景操作">
                <button
                  className="detail-card__save scene-toolbar-card__compact-button scene-toolbar-card__compact-button--primary"
                  disabled={disableActions}
                  onClick={() => {
                    onAddMember?.();
                  }}
                  type="button"
                >
                  添加户型
                </button>
                <button
                  className="detail-card__tool-button scene-toolbar-card__compact-button"
                  disabled={!canUndo || disableActions}
                  onClick={() => {
                    onUndo?.();
                  }}
                  type="button"
                >
                  撤销
                </button>
                <button
                  className="detail-card__tool-button scene-toolbar-card__compact-button"
                  disabled={!canRedo || disableActions}
                  onClick={() => {
                    onRedo?.();
                  }}
                  type="button"
                >
                  重做
                </button>
                <button
                  className="detail-card__tool-button scene-toolbar-card__compact-button"
                  disabled={disableActions}
                  onClick={() => {
                    onCopyScene?.();
                  }}
                  type="button"
                >
                  复制
                </button>
                <button
                  aria-label="导出 Markdown"
                  className="detail-card__tool-button scene-toolbar-card__compact-button"
                  disabled={disableActions}
                  onClick={() => {
                    onExportScene?.();
                  }}
                  type="button"
                >
                  导出
                </button>
                <button
                  className="detail-card__tool-button detail-card__tool-button--danger scene-toolbar-card__compact-button"
                  disabled={disableActions}
                  onClick={() => {
                    onDeleteScene?.();
                  }}
                  type="button"
                >
                  删除
                </button>
              </div>
            </section>
          </div>
        </>
      ) : (
        <div className="scene-toolbar-card__empty">
          <p className="desktop-toolbar__hint">先从左侧打开或新建一个场景。</p>
        </div>
      )}

      {mutationError ? (
        <p className="scene-inline-error" role="status">
          {mutationError}
        </p>
      ) : isBusy ? (
        <p className="scene-inline-hint" role="status">
          {mutationLabel || "处理中"}
        </p>
      ) : null}
    </div>
  );
}

import {
  buildFloorplanAvailabilityText,
  buildFloorplanPriceText,
  buildFloorplanSalesHeadline,
  buildFloorplanTitle
} from "./floorplanDomain.js";
import { DecisionTagButtonGroup } from "./DecisionTagButtonGroup.jsx";

export function FloorplanSummarySection({
  canEditFloorplanDecisionTag,
  canEditFloorplanSummary,
  floorplanEditor,
  floorplanEditorBusy,
  floorplanSummaryEditing,
  floorplanSummaryItems,
  floorplanSummaryVisibleDrafts,
  floorplans,
  onAddFloorplanSummaryDraft,
  onDeleteFloorplanSummaryDraft,
  onEnterFloorplanSummaryEditMode,
  onExitFloorplanSummaryEditMode,
  onFloorplanSummaryDraftChange,
  onOpenFloorplanCard,
  onSaveFloorplanSummary,
  onUpdateFloorplanDecisionTag,
  renderEditableTextInput
}) {
  if (!(floorplans.length > 0 || floorplanEditor)) {
    return null;
  }

  return (
    <section
      className={`detail-section floorplan-summary-section${
        floorplanSummaryEditing ? " detail-section--editor" : ""
      }`}
      aria-label="户型摘要"
    >
      <div
        className={`detail-section__header detail-section__header--editor floorplan-summary-section__header${
          floorplanSummaryEditing ? " is-editing" : ""
        }`}
      >
        <div className="floorplan-summary-section__title">
          <h3>户型摘要</h3>
        </div>
        {canEditFloorplanSummary ? (
          <div className="detail-section__actions floorplan-summary-section__actions">
            {floorplanSummaryEditing ? (
              <>
                <button
                  aria-label="新增户型"
                  className="detail-card__tool-button"
                  disabled={floorplanEditorBusy}
                  onClick={onAddFloorplanSummaryDraft}
                  type="button"
                >
                  新增户型
                </button>
                <button
                  aria-label="保存户型摘要"
                  className="detail-card__save"
                  data-testid="floorplan-summary-save"
                  disabled={floorplanEditorBusy}
                  onClick={() => {
                    void onSaveFloorplanSummary();
                  }}
                  type="button"
                >
                  {floorplanEditorBusy ? "保存中…" : "保存"}
                </button>
              </>
            ) : null}
            <button
              aria-label={floorplanSummaryEditing ? "退出户型摘要编辑" : "编辑户型摘要"}
              className={`detail-card__edit-toggle${
                floorplanSummaryEditing ? " is-active" : ""
              }`}
              data-testid="floorplan-summary-edit-toggle"
              disabled={floorplanEditorBusy}
              onClick={() => {
                if (floorplanSummaryEditing) {
                  onExitFloorplanSummaryEditMode();
                  return;
                }
                onEnterFloorplanSummaryEditMode();
              }}
              type="button"
            >
              {floorplanSummaryEditing ? "退出编辑" : "编辑"}
            </button>
          </div>
        ) : null}
      </div>

      {floorplanEditor?.error ? (
        <p className="detail-card__hint detail-card__hint--danger">
          {floorplanEditor.error.message}
        </p>
      ) : null}

      {floorplanSummaryEditing ? (
        <div className="floorplan-list floorplan-list--editing">
          {floorplanSummaryVisibleDrafts.map((draft, index) => {
            const title = buildFloorplanTitle(draft, index);

            return (
              <article
                className="floorplan-card floorplan-card--editing"
                key={draft.draftId}
              >
                <div className="floorplan-card__body">
                  <div className="floorplan-card__toolbar">
                    <strong>{title}</strong>
                    <button
                      aria-label={`删除户型 ${title}`}
                      className="detail-card__tool-button detail-card__tool-button--danger"
                      disabled={floorplanEditorBusy}
                      onClick={() => {
                        onDeleteFloorplanSummaryDraft(draft);
                      }}
                      type="button"
                    >
                      删除
                    </button>
                  </div>
                  <div className="floorplan-card__editor">
                    {renderEditableTextInput({
                      ariaLabel: "编辑户型名称",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanSummaryDraftChange(
                          draft.draftId,
                          "layout_name",
                          value
                        );
                      },
                      value: draft.layout_name
                    })}
                    {renderEditableTextInput({
                      ariaLabel: "编辑户型结构",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanSummaryDraftChange(
                          draft.draftId,
                          "layout_structure",
                          value
                        );
                      },
                      value: draft.layout_structure
                    })}
                    {renderEditableTextInput({
                      ariaLabel: "编辑户型面积",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanSummaryDraftChange(
                          draft.draftId,
                          "layout_area_text",
                          value
                        );
                      },
                      value: draft.layout_area_text
                    })}
                    {renderEditableTextInput({
                      ariaLabel: "编辑户型总价",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanSummaryDraftChange(
                          draft.draftId,
                          "price_total_effective_text",
                          value
                        );
                      },
                      value: draft.price_total_effective_text
                    })}
                    {renderEditableTextInput({
                      ariaLabel: "编辑户型楼栋分布",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanSummaryDraftChange(
                          draft.draftId,
                          "building_distribution_text",
                          value
                        );
                      },
                      value: draft.building_distribution_text
                    })}
                  </div>
                </div>
              </article>
            );
          })}
          {floorplanSummaryVisibleDrafts.length === 0 ? (
            <p className="detail-inline-note">
              当前没有待保存的户型草稿。点击“新增户型”可以先建一个空白户型。
            </p>
          ) : null}
        </div>
      ) : floorplans.length > 0 ? (
        <div className="floorplan-list">
          {floorplanSummaryItems.map((summaryItem) => {
            const {
              floorplan,
              index,
              preferredImageIndex,
              salesSummary,
              title
            } = summaryItem;

            return (
              <article className="floorplan-card" key={summaryItem.lookupKey}>
                <div className="floorplan-card__body">
                  <div className="floorplan-card__heading">
                    <button
                      className="floorplan-card__title"
                      onClick={() => {
                        void onOpenFloorplanCard(floorplan, index, preferredImageIndex);
                      }}
                      type="button"
                    >
                      {title}
                    </button>
                    <span
                      className={`floorplan-card__sales-summary${
                        salesSummary.hasSalesData ? "" : " is-empty"
                      }`}
                    >
                      {buildFloorplanSalesHeadline(salesSummary)}
                    </span>
                  </div>
                  <p>
                    {[floorplan.layout_structure, floorplan.layout_area_text]
                      .filter(Boolean)
                      .join(" · ") || "面积待补"}
                  </p>
                  <dl className="floorplan-card__meta">
                    <div>
                      <dt>有效总价</dt>
                      <dd>{buildFloorplanPriceText(floorplan)}</dd>
                    </div>
                    <div>
                      <dt>余量</dt>
                      <dd>{buildFloorplanAvailabilityText(floorplan, salesSummary)}</dd>
                    </div>
                  </dl>
                  {canEditFloorplanDecisionTag && floorplan.floorplan_id ? (
                    <DecisionTagButtonGroup
                      ariaLabel={`设置户型标记 ${title}`}
                      className="floorplan-card__decision-tags"
                      disabled={floorplanEditorBusy}
                      onChange={(decisionTag) => {
                        void onUpdateFloorplanDecisionTag?.(
                          floorplan.floorplan_id,
                          decisionTag
                        );
                      }}
                      value={floorplan.decision_tag}
                    />
                  ) : null}
                </div>
              </article>
            );
          })}
        </div>
      ) : (
        <p className="detail-inline-note">当前项目还没有可展示的户型。</p>
      )}
    </section>
  );
}

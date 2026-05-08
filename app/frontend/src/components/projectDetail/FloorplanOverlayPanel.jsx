import {
  buildFloorplanAvailabilityText,
  buildFloorplanContextSelectionKey,
  buildFloorplanPriceText,
  buildFloorplanSalesHeadline,
  buildMediaSource,
  buildPhotoTitle,
  resolveFloorplanSpotTitle
} from "./floorplanDomain.js";
import { DecisionTagButtonGroup } from "./DecisionTagButtonGroup.jsx";
import { resolveDecisionTagLabel } from "../../lib/floorplanDecisionTags.js";

export function FloorplanOverlayPanel({
  canEditFloorplanDecisionTag,
  canEditFloorplanDetail,
  canEditFloorplanNotes,
  canUploadFloorplanMedia,
  currentFloorplanSpot,
  currentFloorplanSpotNotes,
  currentFloorplanSpotPhotos,
  currentTargetLabel,
  floorplanEditor,
  floorplanEditorBusy,
  floorplanOverlayCompactViewport,
  floorplanOverlayDraft,
  floorplanOverlayEditing,
  floorplanOverlayEditMode,
  floorplanSpotEditMode,
  floorplanTabs,
  hasUnlinkedFloorplanContent,
  leadOverlayPhoto,
  mobileFloorplanPanelTab,
  newFloorplanNoteBody,
  onAddFloorplanSpot,
  onClearFloorplanContextSelection,
  onClose,
  onCreateFloorplanNote,
  onDeleteFloorplanSpot,
  onEnterFloorplanOverlayEditMode,
  onEnterFloorplanPointEditMode,
  onExitFloorplanOverlayEditMode,
  onExitFloorplanPointEditMode,
  onFloorplanOverlayDraftChange,
  onFloorplanSpotDraftChange,
  onHandleCameraPhotoUpload,
  onHandleClipboardPhotoUpload,
  onHandlePhotoUpload,
  onImageOverlayDraftChange,
  onNewFloorplanNoteBodyChange,
  onOpenFloorplanPhotoPreview,
  onOverlayNoteDraftChange,
  onReassignFloorplanNote,
  onReassignFloorplanPhoto,
  onReassignSelectedFloorplanContext,
  onReturnToBuildingSales,
  onSaveFloorplanOverlay,
  onSelectFloorplanSpot,
  onSelectFloorplanTab,
  onSelectLeadOverlayPhoto,
  onToggleFloorplanContextSelection,
  onToggleOverlayNoteDelete,
  onToggleOverlayPhotoDelete,
  onToggleUnlinkedFloorplanContent,
  onUpdateFloorplanDecisionTag,
  overlayDisplayedNotes,
  photoCameraInputRef,
  photoUploadInputRef,
  project,
  renderEditableTextInput,
  renderValue,
  selectedContextCount,
  selectedContextItemKeySet,
  selectedFloorplan,
  selectedFloorplanId,
  selectedFloorplanImage,
  selectedFloorplanImageOverlay,
  selectedFloorplanReturnBuildingId,
  selectedFloorplanSalesSummary,
  selectedFloorplanSpotContextLabel,
  selectedFloorplanSpotId,
  selectedFloorplanSpots,
  showUnlinkedFloorplanContent,
  unlinkedFloorplanNotes,
  unlinkedFloorplanPhotos
}) {
  const resolveSpotContextLabel = (spotId) => {
    if (!spotId) {
      return "未关联";
    }

    const spotIndex = selectedFloorplanSpots.findIndex(
      (spotItem) => spotItem.spot_id === spotId
    );
    if (spotIndex < 0) {
      return "未关联";
    }

    return resolveFloorplanSpotTitle(selectedFloorplanSpots[spotIndex], spotIndex);
  };

  const renderSpotOptions = () =>
    selectedFloorplanSpots.map((spotItem, index) => (
      <option key={spotItem.spot_id} value={spotItem.spot_id}>
        {resolveFloorplanSpotTitle(spotItem, index)}
      </option>
    ));

  const compactAvailabilityText = buildFloorplanAvailabilityText(
    selectedFloorplan.item,
    selectedFloorplanSalesSummary
  ).replace(/#\(([^)]+)\)/g, "#$1");

  const showDesktopImageOverlayTools =
    floorplanOverlayEditMode === "image-overlay-edit" && !floorplanOverlayCompactViewport;
  const showCompactOverlayReadOnlyHint =
    floorplanOverlayEditMode === "image-overlay-edit" && floorplanOverlayCompactViewport;

  const renderCompactPhotoActions = ({ inline = false } = {}) =>
    canUploadFloorplanMedia ? (
      <div
        className={`floorplan-overlay__mobile-actions${
          inline ? " floorplan-overlay__mobile-actions--inline" : ""
        }`}
      >
        <button
          aria-label="选择实拍图上传"
          className="detail-card__tool-button"
          disabled={floorplanEditorBusy || !selectedFloorplanId}
          onClick={() => {
            photoUploadInputRef.current?.click();
          }}
          type="button"
        >
          上传实拍图
        </button>
        <button
          aria-label="拍照上传实拍图"
          className="detail-card__tool-button"
          disabled={floorplanEditorBusy || !selectedFloorplanId}
          onClick={() => {
            onHandleCameraPhotoUpload();
          }}
          type="button"
        >
          拍照
        </button>
      </div>
    ) : null;

  const renderCompactNoteComposer = (hintText = null) =>
    canEditFloorplanNotes ? (
      <div className="floorplan-overlay__note-composer floorplan-overlay__note-composer--compact">
        <textarea
          aria-label="新增户型笔记"
          className="detail-card__textarea"
          disabled={floorplanEditorBusy || !selectedFloorplanId}
          onChange={(event) => {
            onNewFloorplanNoteBodyChange(event.target.value);
          }}
          placeholder="补充现场观察、户型优缺点、价格判断…"
          rows={2}
          value={newFloorplanNoteBody}
        />
        <div className="floorplan-overlay__note-composer-actions floorplan-overlay__note-composer-actions--compact">
          {hintText ? <p className="detail-inline-note">{hintText}</p> : null}
          <button
            aria-label="添加户型笔记"
            className="detail-card__tool-button"
            disabled={
              floorplanEditorBusy ||
              !selectedFloorplanId ||
              newFloorplanNoteBody.trim().length === 0
            }
            onClick={() => {
              void onCreateFloorplanNote();
            }}
            type="button"
          >
            添加笔记
          </button>
        </div>
      </div>
    ) : null;

  const renderCompactPhotoList = (
    photoList,
    emptyText,
    contextLabel,
    {
      allowDelete = false,
      allowReassign = false,
      showContextLabel = true,
      showTitle = true,
      bare = false
    } = {}
  ) =>
    photoList.length > 0 ? (
      <div className="floorplan-overlay__photo-strip floorplan-overlay__photo-strip--compact">
        {photoList.map((photoItem, photoIndex) => {
          const photoSrc = buildMediaSource(photoItem);
          if (!photoSrc) {
            return null;
          }

          return (
            <article
              className={`floorplan-overlay__photo-strip-item${
                bare ? " floorplan-overlay__photo-strip-item--bare" : ""
              }${
                photoItem.photo_id === leadOverlayPhoto?.photo_id ? " is-selected" : ""
              }`}
              key={photoItem.photo_id || `${photoSrc}-${photoIndex}`}
            >
              <button
                aria-pressed={photoItem.photo_id === leadOverlayPhoto?.photo_id}
                aria-label={`查看实拍图 ${buildPhotoTitle(photoItem, photoIndex)}`}
                className="floorplan-overlay__mobile-photo-trigger"
                onClick={() => {
                  if (photoItem.spot_id) {
                    onSelectFloorplanSpot(photoItem.spot_id);
                  }
                  onSelectLeadOverlayPhoto(photoItem);
                  onOpenFloorplanPhotoPreview(photoList, photoItem.photo_id, contextLabel);
                }}
                type="button"
              >
                <img
                  alt={`${selectedFloorplan.title} ${buildPhotoTitle(photoItem, photoIndex)}`}
                  className="floorplan-overlay__photo-strip-image"
                  src={photoSrc}
                />
                {showTitle ? <span>{buildPhotoTitle(photoItem, photoIndex)}</span> : null}
                {showContextLabel ? (
                  <small>{resolveSpotContextLabel(photoItem.spot_id)}</small>
                ) : null}
              </button>
              {allowReassign && floorplanOverlayEditing ? (
                <div className="floorplan-overlay__context-card-meta">
                  <label className="floorplan-overlay__context-select">
                    <span>点位</span>
                    <select
                      aria-label={`设置实拍图点位 ${buildPhotoTitle(photoItem, photoIndex)}`}
                      disabled={floorplanEditorBusy}
                      onChange={(event) => {
                        onReassignFloorplanPhoto(
                          photoItem.photo_id,
                          event.target.value || null
                        );
                      }}
                      value={photoItem.spot_id || ""}
                    >
                      <option value="">未关联</option>
                      {renderSpotOptions()}
                    </select>
                  </label>
                  {allowDelete && photoItem.photo_id ? (
                    <button
                      aria-label={`删除图片 ${photoIndex + 1}`}
                      className="floorplan-overlay__note-delete"
                      disabled={floorplanEditorBusy}
                      onClick={() => {
                        onToggleOverlayPhotoDelete(photoItem.photo_id);
                      }}
                      type="button"
                    >
                      删除图片
                    </button>
                  ) : null}
                </div>
              ) : allowDelete && floorplanOverlayEditing ? (
                <button
                  aria-label={`删除图片 ${photoIndex + 1}`}
                  className="floorplan-overlay__note-delete"
                  disabled={floorplanEditorBusy}
                  onClick={() => {
                    onToggleOverlayPhotoDelete(photoItem.photo_id);
                  }}
                  type="button"
                >
                  删除图片
                </button>
              ) : null}
            </article>
          );
        })}
      </div>
    ) : (
      <p className="detail-inline-note">{emptyText}</p>
    );

  const renderCompactNoteList = (noteList, emptyText, { unlinked = false } = {}) =>
    noteList.length > 0 ? (
      <div className="floorplan-overlay__note-list floorplan-overlay__note-list--compact">
        {noteList.map((noteDraft, noteIndex) => (
          <article
            className={`floorplan-overlay__note-card${
              floorplanOverlayEditing ? " is-editing" : ""
            }`}
            key={noteDraft.draftId || noteDraft.note_id || `note-${noteIndex}`}
          >
            {floorplanOverlayEditing && noteDraft.note_id ? (
              <div className="floorplan-overlay__note-header">
                <div className="floorplan-overlay__note-meta">
                  <span className="floorplan-overlay__context-badge">
                    {unlinked ? "未关联" : resolveSpotContextLabel(noteDraft.spot_id)}
                  </span>
                </div>
                <div className="floorplan-overlay__note-actions">
                  {unlinked ? (
                    <label className="floorplan-overlay__context-select">
                      <span>点位</span>
                      <select
                        aria-label={`设置未关联笔记点位 ${noteIndex + 1}`}
                        disabled={floorplanEditorBusy}
                        onChange={(event) => {
                          onReassignFloorplanNote(
                            noteDraft.note_id,
                            event.target.value || null
                          );
                        }}
                        value={noteDraft.spot_id || ""}
                      >
                        <option value="">未关联</option>
                        {renderSpotOptions()}
                      </select>
                    </label>
                  ) : null}
                  <button
                    aria-label={`${unlinked ? "删除未关联笔记" : "删除笔记"} ${noteIndex + 1}`}
                    className="floorplan-overlay__note-delete"
                    disabled={floorplanEditorBusy}
                    onClick={() => {
                      onToggleOverlayNoteDelete(noteDraft.note_id);
                    }}
                    type="button"
                  >
                    删除
                  </button>
                </div>
              </div>
            ) : null}
            {floorplanOverlayEditing && canEditFloorplanNotes ? (
              <textarea
                aria-label={`${unlinked ? "编辑未关联笔记" : "编辑笔记"} ${noteIndex + 1}`}
                className="detail-card__textarea"
                disabled={floorplanEditorBusy}
                onChange={(event) => {
                  onOverlayNoteDraftChange(
                    noteDraft.draftId || noteDraft.note_id,
                    "body",
                    event.target.value
                  );
                }}
                rows={3}
                value={noteDraft.body}
              />
            ) : (
              <p className="floorplan-overlay__note-body">{renderValue(noteDraft.body)}</p>
            )}
          </article>
        ))}
      </div>
    ) : (
      <p className="detail-inline-note">{emptyText}</p>
    );

  if (floorplanOverlayCompactViewport) {
    const compactInfoTabSelected = mobileFloorplanPanelTab !== "spot";
    const compactPointTabSelected = mobileFloorplanPanelTab === "spot";

    const compactFloorplanTabs = (
      <div className="floorplan-overlay__sheet-top-tabs">
        <div className="floorplan-overlay__tabs" role="tablist" aria-label="户型切换">
          {floorplanTabs.map((tabItem) => (
            <button
              aria-selected={tabItem.lookupKey === selectedFloorplan.lookupKey}
              className={`floorplan-overlay__tab${
                tabItem.lookupKey === selectedFloorplan.lookupKey ? " is-selected" : ""
              }`}
              disabled={floorplanOverlayEditing}
              key={tabItem.lookupKey}
              onClick={() => {
                onSelectFloorplanTab(tabItem.floorplan, tabItem.index);
              }}
              role="tab"
              type="button"
            >
              <strong>{tabItem.label}</strong>
            </button>
          ))}
        </div>
      </div>
    );

    const compactSpotTabs =
      selectedFloorplanSpots.length > 0 ? (
        <div className="floorplan-overlay__sheet-top-tabs">
          <div className="floorplan-overlay__tabs" role="tablist" aria-label="点位切换">
            {selectedFloorplanSpots.map((spotItem, index) => (
              <button
                aria-label={`选择点位 ${resolveFloorplanSpotTitle(spotItem, index)}`}
                aria-selected={spotItem.spot_id === selectedFloorplanSpotId}
                className={`floorplan-overlay__tab${
                  spotItem.spot_id === selectedFloorplanSpotId ? " is-selected" : ""
                } floorplan-overlay__tab--spot-index`}
                key={spotItem.spot_id}
                onClick={() => {
                  onSelectFloorplanSpot(spotItem.spot_id);
                }}
                role="tab"
                type="button"
              >
                <strong>{index + 1}</strong>
              </button>
            ))}
          </div>
        </div>
      ) : null;

    const renderCompactInfoTab = () => (
      <>
        <section className="floorplan-overlay__mobile-card" aria-label="户型基础信息">
          <div className="floorplan-overlay__mobile-sheet-header">
            <div className="floorplan-overlay__mobile-sheet-header-copy">
              <div className="floorplan-overlay__mobile-sheet-header-title-row">
                <h3 className="floorplan-overlay__mobile-sheet-title">{selectedFloorplan.title}</h3>
                {compactInfoHeaderActions}
              </div>
              <div className="floorplan-overlay__mobile-info-summary">
                <span>
                  {selectedFloorplanSpots.length} 点位 · {unlinkedFloorplanPhotos.length} 未关联图 ·{" "}
                  {unlinkedFloorplanNotes.length} 未关联记
                </span>
              </div>
            </div>
          </div>
          <div
            className={`floorplan-overlay__metrics${
              floorplanOverlayEditing ? " is-editing" : ""
            } floorplan-overlay__metrics--compact-card`}
          >
            <div className="floorplan-overlay__metric floorplan-overlay__metric--wide floorplan-overlay__metric--availability">
              <dt>在售分布</dt>
              <dd>
                <span className="floorplan-overlay__availability-combined">
                  {`${buildFloorplanSalesHeadline(selectedFloorplanSalesSummary)} · ${compactAvailabilityText}`}
                </span>
              </dd>
            </div>
            <div className="floorplan-overlay__metric-pair floorplan-overlay__metric-pair--compact">
              <div className="floorplan-overlay__metric">
                <dt>入户面积</dt>
                <dd>
                  {floorplanOverlayEditing
                    ? renderEditableTextInput({
                        ariaLabel: "编辑详情入户面积",
                        disabled: floorplanEditorBusy,
                        onChange: (value) => {
                          onFloorplanOverlayDraftChange("entry_area_text", value);
                        },
                        value: floorplanOverlayDraft?.entry_area_text ?? ""
                      })
                    : renderValue(selectedFloorplan.item.entry_area_text, "")}
                </dd>
              </div>
              <div className="floorplan-overlay__metric">
                <dt>总面积</dt>
                <dd>
                  {floorplanOverlayEditing
                    ? renderEditableTextInput({
                        ariaLabel: "编辑详情总面积",
                        disabled: floorplanEditorBusy,
                        onChange: (value) => {
                          onFloorplanOverlayDraftChange("total_area_text", value);
                        },
                        value: floorplanOverlayDraft?.total_area_text ?? ""
                      })
                    : renderValue(selectedFloorplan.item.total_area_text, "")}
                </dd>
              </div>
            </div>
            <div className="floorplan-overlay__metric floorplan-overlay__metric--price">
              <dt>有效总价</dt>
              <dd>
                {floorplanOverlayEditing
                  ? renderEditableTextInput({
                      ariaLabel: "编辑详情有效总价",
                      disabled: floorplanEditorBusy,
                      onChange: (value) => {
                        onFloorplanOverlayDraftChange("price_total_effective_text", value);
                      },
                      value: floorplanOverlayDraft?.price_total_effective_text ?? ""
                    })
                  : buildFloorplanPriceText(selectedFloorplan.item)}
              </dd>
            </div>
          </div>
        </section>

        <section className="floorplan-overlay__mobile-card" aria-label="未关联实拍图">
          <div className="floorplan-overlay__section-heading floorplan-overlay__section-heading--actions">
            <div className="floorplan-overlay__section-heading-copy">
              <h4>未关联实拍图</h4>
            </div>
            {renderCompactPhotoActions({ inline: true })}
          </div>
          {unlinkedFloorplanPhotos.length > 0 ? (
            <div className="floorplan-overlay__photo-strip floorplan-overlay__photo-strip--compact">
              {unlinkedFloorplanPhotos.map((photoItem, photoIndex) => {
                const photoSrc = buildMediaSource(photoItem);
                if (!photoSrc) {
                  return null;
                }

                return (
                  <article
                    className="floorplan-overlay__photo-strip-item floorplan-overlay__photo-strip-item--unlinked"
                    key={photoItem.photo_id || `${photoSrc}-${photoIndex}`}
                  >
                    <button
                      aria-label={`查看实拍图 ${buildPhotoTitle(photoItem, photoIndex)}`}
                      className="floorplan-overlay__mobile-photo-trigger"
                      onClick={() => {
                        onOpenFloorplanPhotoPreview(
                          unlinkedFloorplanPhotos,
                          photoItem.photo_id,
                          "未关联内容"
                        );
                      }}
                      type="button"
                    >
                      <img
                        alt={`${selectedFloorplan.title} ${buildPhotoTitle(photoItem, photoIndex)}`}
                        className="floorplan-overlay__photo-strip-image"
                        src={photoSrc}
                      />
                    </button>
                    {floorplanOverlayEditing ? (
                      <div className="floorplan-overlay__context-card-meta">
                        <label className="floorplan-overlay__context-select">
                          <span>点位</span>
                          <select
                            aria-label={`设置实拍图点位 ${buildPhotoTitle(
                              photoItem,
                              photoIndex
                            )}`}
                            disabled={floorplanEditorBusy}
                            onChange={(event) => {
                              onReassignFloorplanPhoto(
                                photoItem.photo_id,
                                event.target.value || null
                              );
                            }}
                            value={photoItem.spot_id || ""}
                          >
                            <option value="">未关联</option>
                            {renderSpotOptions()}
                          </select>
                        </label>
                        {photoItem.photo_id ? (
                          <button
                            aria-label={`删除未关联图片 ${photoIndex + 1}`}
                            className="floorplan-overlay__note-delete"
                            disabled={floorplanEditorBusy}
                            onClick={() => {
                              onToggleOverlayPhotoDelete(photoItem.photo_id);
                            }}
                            type="button"
                          >
                            删除图片
                          </button>
                        ) : null}
                      </div>
                    ) : null}
                  </article>
                );
              })}
            </div>
          ) : (
            <p className="detail-inline-note">当前没有未关联图片。</p>
          )}
        </section>

        <section className="floorplan-overlay__mobile-card" aria-label="未关联笔记">
          <div className="floorplan-overlay__section-heading">
            <div className="floorplan-overlay__section-heading-copy">
              <h4>未关联笔记</h4>
            </div>
          </div>
          {renderCompactNoteList(unlinkedFloorplanNotes, "当前没有未关联笔记。", {
            unlinked: true
          })}
          {renderCompactNoteComposer()}
        </section>
      </>
    );

    const renderCompactPointTab = () => {
      if (!currentFloorplanSpot) {
        return (
          <section className="floorplan-overlay__mobile-card" aria-label="当前点位空态">
            <div className="floorplan-overlay__section-heading">
              <div className="floorplan-overlay__section-heading-copy">
                <h4>点位详情</h4>
                <span>尚未选中点位</span>
              </div>
            </div>
            <p className="detail-inline-note">
              {showCompactOverlayReadOnlyHint
                ? "当前评测图只用于查看点位对齐；切回户型图后再选点或长按建点。"
                : "点一下主图上的点位可在这里查看详情；长按户型图空白处可新增点位。"}
            </p>
          </section>
        );
      }

      return (
        <>
          <section className="floorplan-overlay__mobile-card" aria-label="当前点位概览">
            <div className="floorplan-overlay__mobile-sheet-header">
              <div className="floorplan-overlay__mobile-sheet-header-copy">
                <div className="floorplan-overlay__mobile-sheet-header-title-row">
                  <strong>{selectedFloorplanSpotContextLabel}</strong>
                  {compactPointHeaderActions}
                </div>
              </div>
            </div>

            {floorplanSpotEditMode ? (
              <div className="floorplan-overlay__mobile-field-group">
                <label className="floorplan-overlay__mobile-field">
                  <span>点位名称</span>
                  {renderEditableTextInput({
                    ariaLabel: "编辑点位标题",
                    disabled: floorplanEditorBusy,
                    onChange: (value) => {
                      onFloorplanSpotDraftChange(
                        currentFloorplanSpot.spot_id,
                        "title",
                        value
                      );
                    },
                    value: currentFloorplanSpot.title
                  })}
                </label>
                <button
                  className="detail-card__tool-button detail-card__tool-button--danger"
                  onClick={() => {
                    onDeleteFloorplanSpot(currentFloorplanSpot.spot_id);
                  }}
                  type="button"
                >
                  删除当前点位
                </button>
              </div>
            ) : null}
          </section>

          <section className="floorplan-overlay__mobile-card" aria-label="当前点位实拍图">
            <div className="floorplan-overlay__section-heading floorplan-overlay__section-heading--actions">
              <div className="floorplan-overlay__section-heading-copy">
                <h4>实拍图</h4>
              </div>
              {renderCompactPhotoActions({ inline: true })}
            </div>
            {renderCompactPhotoList(
              currentFloorplanSpotPhotos,
              "当前点位还没有实拍图。",
              selectedFloorplanSpotContextLabel,
              {
                allowDelete: true,
                allowReassign: true,
                showContextLabel: false,
                showTitle: false,
                bare: true
              }
            )}
          </section>

          <section className="floorplan-overlay__mobile-card" aria-label="当前点位笔记">
            <div className="floorplan-overlay__section-heading">
              <div className="floorplan-overlay__section-heading-copy">
                <h4>笔记</h4>
              </div>
            </div>
            {renderCompactNoteList(currentFloorplanSpotNotes, "当前点位还没有笔记。")}
            {renderCompactNoteComposer()}
          </section>
        </>
      );
    };

    const compactInfoHeaderActions = canEditFloorplanDetail ? (
      <div className="floorplan-overlay__header-actions floorplan-overlay__header-actions--inline">
        {floorplanOverlayEditing ? (
          <button
            aria-label="保存户型详情"
            className="detail-card__save"
            data-testid="floorplan-overlay-save"
            disabled={floorplanEditorBusy}
            onClick={() => {
              void onSaveFloorplanOverlay();
            }}
            type="button"
          >
            {floorplanEditorBusy ? "保存中…" : "保存"}
          </button>
        ) : null}
        <button
          aria-label={floorplanOverlayEditing ? "退出户型详情编辑" : "编辑户型详情"}
          className={`detail-card__edit-toggle${
            floorplanOverlayEditing ? " is-active" : ""
          }`}
          data-testid="floorplan-overlay-edit-toggle"
          disabled={floorplanEditorBusy}
          onClick={() => {
            if (floorplanOverlayEditing) {
              onExitFloorplanOverlayEditMode();
              return;
            }
            onEnterFloorplanOverlayEditMode();
          }}
          type="button"
        >
          {floorplanOverlayEditing ? "退出编辑" : "编辑"}
        </button>
      </div>
    ) : null;

    const compactPointHeaderActions = canEditFloorplanDetail ? (
      <div className="floorplan-overlay__header-actions floorplan-overlay__header-actions--inline">
        {floorplanOverlayEditing ? (
          <button
            aria-label="保存户型详情"
            className="detail-card__save"
            data-testid="floorplan-overlay-save"
            disabled={floorplanEditorBusy}
            onClick={() => {
              void onSaveFloorplanOverlay();
            }}
            type="button"
          >
            {floorplanEditorBusy ? "保存中…" : "保存"}
          </button>
        ) : null}
        <button
          aria-label={floorplanOverlayEditing ? "退出户型详情编辑" : "编辑户型详情"}
          className={`detail-card__edit-toggle${floorplanOverlayEditing ? " is-active" : ""}`}
          data-testid="floorplan-overlay-edit-toggle"
          disabled={floorplanEditorBusy}
          onClick={() => {
            if (floorplanOverlayEditing) {
              onExitFloorplanOverlayEditMode();
              return;
            }
            onEnterFloorplanOverlayEditMode();
          }}
          type="button"
        >
          {floorplanOverlayEditing ? "退出编辑" : "编辑"}
        </button>
      </div>
    ) : null;

    return (
      <div className="floorplan-overlay__panel floorplan-overlay__panel--compact">
        <div className="floorplan-overlay__mobile-top-stack">
          {compactPointTabSelected ? compactSpotTabs : compactFloorplanTabs}
        </div>

        <p className="detail-card__eyebrow">户型详情</p>

        {floorplanEditor?.error ? (
          <p className="detail-card__hint detail-card__hint--danger">
            {floorplanEditor.error.message}
          </p>
        ) : null}

        {floorplanOverlayEditing ? (
          <div className="floorplan-overlay__edit-banner" role="status">
            <strong>
              {showCompactOverlayReadOnlyHint
                ? "参考图只读"
                : floorplanSpotEditMode
                  ? "点位编辑模式"
                  : "草稿编辑中"}
            </strong>
            <p>
              {showCompactOverlayReadOnlyHint
                ? "当前参考图仅查看对齐点位；切回户型图后可长按建点或拖动已有点位。"
                : floorplanSpotEditMode
                  ? "长按户型图空白处新建点位；拖动圆点或箭头可调整当前点位。"
                  : "当前草稿会话已开启；信息页可继续编辑摘要，点位页可补图记笔记或进入拖点编辑。"}
            </p>
          </div>
        ) : null}

        <section
          className="floorplan-overlay__workspace floorplan-overlay__workspace--compact"
          aria-label="点位上下文"
        >
          <input
            accept="image/*"
            aria-label="上传实拍图文件"
            onChange={(event) => {
              const file = event.target.files?.[0] || null;
              if (file) {
                void onHandlePhotoUpload(file);
              }
              event.target.value = "";
            }}
            ref={photoUploadInputRef}
            style={{ display: "none" }}
            type="file"
          />
          <input
            accept="image/*"
            aria-label="拍照上传实拍图文件"
            capture="environment"
            onChange={(event) => {
              const file = event.target.files?.[0] || null;
              if (file) {
                void onHandlePhotoUpload(file);
              }
              event.target.value = "";
            }}
            ref={photoCameraInputRef}
            style={{ display: "none" }}
            type="file"
          />
          {compactPointTabSelected ? renderCompactPointTab() : renderCompactInfoTab()}
        </section>
      </div>
    );
  }

  return (
    <div className="floorplan-overlay__panel">
      <div className="floorplan-overlay__header">
        <div className="floorplan-overlay__header-copy">
          <div className="floorplan-overlay__tabs" role="tablist" aria-label="户型切换">
            {floorplanTabs.map((tabItem) => (
              <button
                aria-selected={tabItem.lookupKey === selectedFloorplan.lookupKey}
                className={`floorplan-overlay__tab${
                  tabItem.lookupKey === selectedFloorplan.lookupKey ? " is-selected" : ""
                }`}
                disabled={floorplanOverlayEditing}
                key={tabItem.lookupKey}
                onClick={() => {
                  onSelectFloorplanTab(tabItem.floorplan, tabItem.index);
                }}
                role="tab"
                type="button"
              >
                <strong>{tabItem.label}</strong>
                <span>
                  {tabItem.salesSummary.hasSalesData
                    ? tabItem.salesSummary.availableCount > 0
                      ? `余${tabItem.salesSummary.availableCount}`
                      : "售罄"
                    : "待补"}
                </span>
              </button>
            ))}
          </div>
          <p className="detail-card__eyebrow">户型详情</p>
          <div className="floorplan-overlay__title-row">
            <h3>{selectedFloorplan.title}</h3>
            {floorplanOverlayCompactViewport && canEditFloorplanDetail ? (
              <div className="floorplan-overlay__header-actions floorplan-overlay__header-actions--inline">
                {floorplanOverlayEditing ? (
                  <button
                    aria-label="保存户型详情"
                    className="detail-card__save"
                    data-testid="floorplan-overlay-save"
                    disabled={floorplanEditorBusy}
                    onClick={() => {
                      void onSaveFloorplanOverlay();
                    }}
                    type="button"
                  >
                    {floorplanEditorBusy ? "保存中…" : "保存"}
                  </button>
                ) : null}
                <button
                  aria-label={floorplanOverlayEditing ? "退出户型详情编辑" : "编辑户型详情"}
                  className={`detail-card__edit-toggle${
                    floorplanOverlayEditing ? " is-active" : ""
                  }`}
                  data-testid="floorplan-overlay-edit-toggle"
                  disabled={floorplanEditorBusy}
                  onClick={() => {
                    if (floorplanOverlayEditing) {
                      onExitFloorplanOverlayEditMode();
                      return;
                    }
                    onEnterFloorplanOverlayEditMode();
                  }}
                  type="button"
                >
                  {floorplanOverlayEditing ? "退出编辑" : "编辑"}
                </button>
              </div>
            ) : null}
          </div>
          <div className="floorplan-overlay__subtitle-row">
            <p className="floorplan-overlay__subtitle">
              {[
                project.display_name,
                selectedFloorplan.item.layout_structure,
                selectedFloorplan.item.layout_area_text
              ]
                .filter(Boolean)
                .join(" · ") || "当前户型摘要待补齐"}
            </p>
            <p className="floorplan-overlay__sales-inline">
              {buildFloorplanSalesHeadline(selectedFloorplanSalesSummary)}
            </p>
          </div>
        </div>
        {!floorplanOverlayCompactViewport ? (
          <div className="floorplan-overlay__header-actions">
            {selectedFloorplanReturnBuildingId ? (
              <button
                aria-label="返回楼栋销售"
                className="detail-card__tool-button"
                onClick={onReturnToBuildingSales}
                type="button"
              >
                返回楼栋销售
              </button>
            ) : null}
            {canEditFloorplanDetail ? (
              <>
                {floorplanOverlayEditing ? (
                  <button
                    aria-label="保存户型详情"
                    className="detail-card__save"
                    data-testid="floorplan-overlay-save"
                    disabled={floorplanEditorBusy}
                    onClick={() => {
                      void onSaveFloorplanOverlay();
                    }}
                    type="button"
                  >
                    {floorplanEditorBusy ? "保存中…" : "保存"}
                  </button>
                ) : null}
                <button
                  aria-label={floorplanOverlayEditing ? "退出户型详情编辑" : "编辑户型详情"}
                  className={`detail-card__edit-toggle${
                    floorplanOverlayEditing ? " is-active" : ""
                  }`}
                  data-testid="floorplan-overlay-edit-toggle"
                  disabled={floorplanEditorBusy}
                  onClick={() => {
                    if (floorplanOverlayEditing) {
                      onExitFloorplanOverlayEditMode();
                      return;
                    }
                    onEnterFloorplanOverlayEditMode();
                  }}
                  type="button"
                >
                  {floorplanOverlayEditing ? "退出编辑" : "编辑"}
                </button>
              </>
            ) : null}
            <button
              aria-label="关闭户型卡片"
              className="floorplan-overlay__close"
              onClick={onClose}
              type="button"
            >
              关闭
            </button>
          </div>
        ) : null}
      </div>

      {floorplanEditor?.error ? (
        <p className="detail-card__hint detail-card__hint--danger">
          {floorplanEditor.error.message}
        </p>
      ) : null}

      {floorplanOverlayEditing ? (
        <div className="floorplan-overlay__edit-banner" role="status">
          <strong>
            {showDesktopImageOverlayTools ? "图片对齐模式" : "点位编辑模式"}
          </strong>
          <p>
            {showDesktopImageOverlayTools
              ? "当前图片只调整参考图点位层的位置、范围与显隐；保存后统一落盘。"
              : showCompactOverlayReadOnlyHint
                ? "移动端不提供参考图对齐；切回户型图后可继续拖动点位、补图和记笔记。"
              : "可新增点位、改标题、移动落点并关联实拍图；文字字段与点位改动都会在保存后落盘。"}
          </p>
        </div>
      ) : null}

      <dl
        className={`floorplan-overlay__metrics${
          floorplanOverlayEditing ? " is-editing" : ""
        }`}
      >
        <div className="floorplan-overlay__metric floorplan-overlay__metric--wide">
          <dt>在售分布</dt>
          <dd>
            {buildFloorplanAvailabilityText(
              selectedFloorplan.item,
              selectedFloorplanSalesSummary
            )}
          </dd>
        </div>
        <div className="floorplan-overlay__metric">
          <dt>入户面积</dt>
          <dd>
            {floorplanOverlayEditing
              ? renderEditableTextInput({
                  ariaLabel: "编辑详情入户面积",
                  disabled: floorplanEditorBusy,
                  onChange: (value) => {
                    onFloorplanOverlayDraftChange("entry_area_text", value);
                  },
                  value: floorplanOverlayDraft?.entry_area_text ?? ""
                })
              : renderValue(selectedFloorplan.item.entry_area_text, "")}
          </dd>
        </div>
        <div className="floorplan-overlay__metric">
          <dt>总面积</dt>
          <dd>
            {floorplanOverlayEditing
              ? renderEditableTextInput({
                  ariaLabel: "编辑详情总面积",
                  disabled: floorplanEditorBusy,
                  onChange: (value) => {
                    onFloorplanOverlayDraftChange("total_area_text", value);
                  },
                  value: floorplanOverlayDraft?.total_area_text ?? ""
                })
              : renderValue(selectedFloorplan.item.total_area_text, "")}
          </dd>
        </div>
        <div className="floorplan-overlay__metric floorplan-overlay__metric--price">
          <dt>有效总价</dt>
          <dd>
            {floorplanOverlayEditing
              ? renderEditableTextInput({
                  ariaLabel: "编辑详情有效总价",
                  disabled: floorplanEditorBusy,
                  onChange: (value) => {
                    onFloorplanOverlayDraftChange("price_total_effective_text", value);
                  },
                  value: floorplanOverlayDraft?.price_total_effective_text ?? ""
                })
              : buildFloorplanPriceText(selectedFloorplan.item)}
          </dd>
        </div>
      </dl>
      {canEditFloorplanDecisionTag ? (
        <section
          className="floorplan-overlay__decision-tag-section"
          aria-label="当前户型标记"
        >
          <div className="floorplan-overlay__section-heading floorplan-overlay__section-heading--actions">
            <div className="floorplan-overlay__section-heading-copy">
              <h4>自定义标记</h4>
              <span>
                {resolveDecisionTagLabel(selectedFloorplan.item.decision_tag)}
              </span>
            </div>
          </div>
          <DecisionTagButtonGroup
            ariaLabel="设置户型标记"
            className="floorplan-overlay__decision-tags"
            disabled={floorplanEditorBusy || floorplanOverlayEditing || !selectedFloorplanId}
            onChange={(decisionTag) => {
              void onUpdateFloorplanDecisionTag?.(selectedFloorplanId, decisionTag);
            }}
            value={selectedFloorplan.item.decision_tag}
          />
        </section>
      ) : null}

      <section className="floorplan-overlay__workspace" aria-label="点位上下文">
        <input
          accept="image/*"
          aria-label="上传实拍图文件"
          onChange={(event) => {
            const file = event.target.files?.[0] || null;
            if (file) {
              void onHandlePhotoUpload(file);
            }
            event.target.value = "";
          }}
          ref={photoUploadInputRef}
          style={{ display: "none" }}
          type="file"
        />
        <input
          accept="image/*"
          aria-label="拍照上传实拍图文件"
          capture="environment"
          onChange={(event) => {
            const file = event.target.files?.[0] || null;
            if (file) {
              void onHandlePhotoUpload(file);
            }
            event.target.value = "";
          }}
          ref={photoCameraInputRef}
          style={{ display: "none" }}
          type="file"
        />
        <div className="floorplan-overlay__context-panel">
          <div className="detail-section__header detail-section__header--editor floorplan-overlay__attachment-section-header">
            <div className="floorplan-overlay__attachment-section-summary">
              <h4>当前点位</h4>
              <span>
                {currentFloorplanSpot
                  ? `${selectedFloorplanSpotContextLabel} · ${currentFloorplanSpotPhotos.length} 图 ${currentFloorplanSpotNotes.length} 记`
                  : hasUnlinkedFloorplanContent
                    ? `未关联内容 · ${unlinkedFloorplanPhotos.length} 图 ${unlinkedFloorplanNotes.length} 记`
                    : "还没有点位内容"}
              </span>
            </div>
            <div className="detail-section__actions floorplan-overlay__attachment-section-actions">
              {canEditFloorplanDetail ? (
                <button
                  className="detail-card__tool-button"
                  disabled={floorplanEditorBusy || !selectedFloorplanId}
                  onClick={() => {
                    void onAddFloorplanSpot();
                  }}
                  type="button"
                >
                  创建点位
                </button>
              ) : null}
            </div>
          </div>

          {selectedFloorplanSpots.length > 0 ? (
            <div className="floorplan-overlay__spot-selector">
              {selectedFloorplanSpots.map((spotItem, index) => (
                <button
                  aria-pressed={spotItem.spot_id === selectedFloorplanSpotId}
                  className={`floorplan-overlay__spot-chip${
                    spotItem.spot_id === selectedFloorplanSpotId ? " is-selected" : ""
                  }`}
                  key={spotItem.spot_id}
                  onClick={() => {
                    onSelectFloorplanSpot(spotItem.spot_id);
                  }}
                  type="button"
                >
                  {resolveFloorplanSpotTitle(spotItem, index)}
                </button>
              ))}
            </div>
          ) : null}

          {floorplanOverlayEditing ? (
            <div className="floorplan-overlay__context-toolbar">
              <span>
                当前目标：<strong>{currentTargetLabel}</strong>
                {selectedContextCount > 0 ? ` · 已选 ${selectedContextCount} 项` : ""}
              </span>
              <div className="floorplan-overlay__context-toolbar-actions">
                <button
                  className="detail-card__tool-button"
                  disabled={selectedContextCount === 0 || !selectedFloorplanSpotId}
                  onClick={() => {
                    onReassignSelectedFloorplanContext(selectedFloorplanSpotId);
                  }}
                  type="button"
                >
                  关联到当前点位
                </button>
                <button
                  className="detail-card__tool-button"
                  disabled={selectedContextCount === 0}
                  onClick={() => {
                    onReassignSelectedFloorplanContext(null);
                  }}
                  type="button"
                >
                  移到未关联
                </button>
                <button
                  className="detail-card__tool-button"
                  disabled={selectedContextCount === 0}
                  onClick={onClearFloorplanContextSelection}
                  type="button"
                >
                  清空选择
                </button>
              </div>
            </div>
          ) : null}

          <div className="floorplan-overlay__spot-editor-card">
            {showDesktopImageOverlayTools ? (
              <div className="floorplan-overlay__spot-editor-header">
                <div>
                  <h4>图片对齐</h4>
                  <span>当前参考图 overlay</span>
                </div>
              </div>
            ) : null}

            {showDesktopImageOverlayTools ? (
              <div className="floorplan-overlay__overlay-controls">
                <label className="floorplan-overlay__toggle-row">
                  <input
                    checked={Boolean(selectedFloorplanImageOverlay.visible)}
                    onChange={(event) => {
                      onImageOverlayDraftChange(
                        selectedFloorplanImage?.image_id,
                        "visible",
                        event.target.checked
                      );
                    }}
                    type="checkbox"
                  />
                  显示点位层
                </label>
                <p className="detail-inline-note">
                  勾选后可直接在左侧图片上拖动框体移动点位层，拖右下角手柄缩放范围。
                </p>
              </div>
            ) : currentFloorplanSpot ? (
              <div className="floorplan-overlay__spot-editor-fields">
                {floorplanOverlayEditing ? (
                  <>
                    <div className="floorplan-overlay__spot-field-grid">
                      <div style={{ gridColumn: "1 / -1" }}>
                        <span>点位名称</span>
                        {renderEditableTextInput({
                          ariaLabel: "编辑点位标题",
                          disabled: floorplanEditorBusy,
                          onChange: (value) => {
                            onFloorplanSpotDraftChange(
                              currentFloorplanSpot.spot_id,
                              "title",
                              value
                            );
                          },
                          value: currentFloorplanSpot.title
                        })}
                      </div>
                    </div>
                    <p className="detail-inline-note">
                      {showCompactOverlayReadOnlyHint
                        ? "当前参考图仅保留点位上下文；切回户型图后可直接拖动圆点或箭头调整位置与朝向。"
                        : "选中点位后，可直接在左侧户型图上拖动圆点调整位置、拖动箭头调整朝向，也可点击目标位置落点。"}
                    </p>
                    <button
                      className="detail-card__tool-button detail-card__tool-button--danger"
                      onClick={() => {
                        onDeleteFloorplanSpot(currentFloorplanSpot.spot_id);
                      }}
                      type="button"
                    >
                      删除当前点位
                    </button>
                  </>
                ) : null}
              </div>
            ) : (
              <p className="detail-inline-note">
                当前还没有点位。可先创建点位，再补图片或笔记。
              </p>
            )}
          </div>

          <section className="floorplan-overlay__context-section" aria-label="当前点位实拍图">
            <div className="floorplan-overlay__section-heading floorplan-overlay__section-heading--actions">
              <div className="floorplan-overlay__section-heading-copy">
                <h4>实拍图</h4>
                <span>{currentFloorplanSpotPhotos.length} 张</span>
              </div>
              {canUploadFloorplanMedia ? (
                <div className="detail-section__actions floorplan-overlay__attachment-section-actions">
                  <button
                    aria-label="选择实拍图上传"
                    className="detail-card__tool-button"
                    disabled={floorplanEditorBusy || !selectedFloorplanId}
                    onClick={() => {
                      photoUploadInputRef.current?.click();
                    }}
                    type="button"
                  >
                    上传实拍图
                  </button>
                  {!floorplanOverlayCompactViewport ? (
                    <button
                      aria-label="从剪贴板获取实拍图"
                      className="detail-card__tool-button"
                      disabled={floorplanEditorBusy || !selectedFloorplanId}
                      onClick={() => {
                        void onHandleClipboardPhotoUpload();
                      }}
                      type="button"
                    >
                      从剪贴板获取
                    </button>
                  ) : null}
                  <button
                    aria-label="拍照上传实拍图"
                    className="detail-card__tool-button"
                    disabled={floorplanEditorBusy || !selectedFloorplanId}
                    onClick={() => {
                      onHandleCameraPhotoUpload();
                    }}
                    type="button"
                  >
                    拍照
                  </button>
                </div>
              ) : null}
            </div>

            {leadOverlayPhoto && buildMediaSource(leadOverlayPhoto) ? (
              <div className="floorplan-overlay__lead-photo-card">
                <button
                  aria-label={`查看实拍图 ${buildPhotoTitle(leadOverlayPhoto, 0)}`}
                  className="floorplan-overlay__lead-photo-preview"
                  onClick={() => {
                    onOpenFloorplanPhotoPreview(
                      currentFloorplanSpotPhotos,
                      leadOverlayPhoto.photo_id,
                      selectedFloorplanSpotContextLabel
                    );
                  }}
                  type="button"
                >
                  <img
                    alt={`${selectedFloorplan.title} ${buildPhotoTitle(leadOverlayPhoto, 0)}`}
                    className="floorplan-overlay__lead-photo-image"
                    src={buildMediaSource(leadOverlayPhoto)}
                  />
                </button>
                <div className="floorplan-overlay__lead-photo-meta">
                  <strong>{buildPhotoTitle(leadOverlayPhoto, 0)}</strong>
                  <span>{resolveSpotContextLabel(leadOverlayPhoto.spot_id)}</span>
                  {floorplanOverlayEditing ? (
                    <div className="floorplan-overlay__lead-photo-actions">
                      <label className="floorplan-overlay__context-select">
                        <span>点位</span>
                        <select
                          aria-label={`设置实拍图点位 ${buildPhotoTitle(leadOverlayPhoto, 0)}`}
                          disabled={floorplanEditorBusy}
                          onChange={(event) => {
                            onReassignFloorplanPhoto(
                              leadOverlayPhoto.photo_id,
                              event.target.value || null
                            );
                          }}
                          value={leadOverlayPhoto.spot_id || ""}
                        >
                          <option value="">未关联</option>
                          {renderSpotOptions()}
                        </select>
                      </label>
                      <label className="floorplan-overlay__context-check">
                        <input
                          aria-label={`选中实拍图 ${buildPhotoTitle(leadOverlayPhoto, 0)}`}
                          checked={selectedContextItemKeySet.has(
                            buildFloorplanContextSelectionKey(
                              "photo",
                              leadOverlayPhoto.photo_id
                            )
                          )}
                          onChange={() => {
                            onToggleFloorplanContextSelection(
                              "photo",
                              leadOverlayPhoto.photo_id
                            );
                          }}
                          type="checkbox"
                        />
                        选中
                      </label>
                      {floorplanSpotEditMode ? (
                        <button
                          className="detail-card__tool-button detail-card__tool-button--danger"
                          disabled={floorplanEditorBusy}
                          onClick={() => {
                            onToggleOverlayPhotoDelete(leadOverlayPhoto.photo_id);
                          }}
                          type="button"
                        >
                          删除图片
                        </button>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              </div>
            ) : (
              <div className="floorplan-overlay__lead-photo-empty">
                <strong>当前点位还没有实拍图</strong>
                <span>可先建点位，现场再补图。</span>
              </div>
            )}

            {currentFloorplanSpotPhotos.length > 0 ? (
              <div className="floorplan-overlay__photo-strip" aria-label="当前点位实拍图列表">
                {currentFloorplanSpotPhotos.map((photoItem, photoIndex) => {
                  const photoSrc = buildMediaSource(photoItem);
                  if (!photoSrc) {
                    return null;
                  }

                  return (
                    <button
                      aria-pressed={photoItem.photo_id === leadOverlayPhoto?.photo_id}
                      aria-label={`查看实拍图 ${buildPhotoTitle(photoItem, photoIndex)}`}
                      className={`floorplan-overlay__photo-strip-item${
                        photoItem.photo_id === leadOverlayPhoto?.photo_id
                          ? " is-selected"
                          : ""
                      }`}
                      key={photoItem.photo_id || `${photoSrc}-${photoIndex}`}
                      onClick={() => {
                        onSelectLeadOverlayPhoto(photoItem);
                      }}
                      type="button"
                    >
                      <img
                        alt={`${selectedFloorplan.title} ${buildPhotoTitle(photoItem, photoIndex)}`}
                        className="floorplan-overlay__photo-strip-image"
                        src={photoSrc}
                      />
                      <span>{buildPhotoTitle(photoItem, photoIndex)}</span>
                      <small>{resolveSpotContextLabel(photoItem.spot_id)}</small>
                      {floorplanOverlayEditing ? (
                        <label
                          className="floorplan-overlay__context-check floorplan-overlay__context-check--overlay"
                          onClick={(event) => {
                            event.stopPropagation();
                          }}
                        >
                          <input
                            aria-label={`选中实拍图 ${buildPhotoTitle(photoItem, photoIndex)}`}
                            checked={selectedContextItemKeySet.has(
                              buildFloorplanContextSelectionKey("photo", photoItem.photo_id)
                            )}
                            onChange={() => {
                              onToggleFloorplanContextSelection("photo", photoItem.photo_id);
                            }}
                            type="checkbox"
                          />
                        </label>
                      ) : null}
                    </button>
                  );
                })}
              </div>
            ) : null}
          </section>

          <section className="floorplan-overlay__context-section" aria-label="当前点位笔记">
            <div className="floorplan-overlay__section-heading floorplan-overlay__section-heading--actions">
              <div className="floorplan-overlay__section-heading-copy">
                <h4>笔记</h4>
                <span>{overlayDisplayedNotes.length} 条</span>
              </div>
              {canEditFloorplanNotes ? (
                <div className="detail-section__actions floorplan-overlay__attachment-section-actions">
                  <button
                    aria-label="添加户型笔记"
                    className="detail-card__tool-button"
                    disabled={
                      floorplanEditorBusy ||
                      !selectedFloorplanId ||
                      newFloorplanNoteBody.trim().length === 0
                    }
                    onClick={() => {
                      void onCreateFloorplanNote();
                    }}
                    type="button"
                  >
                    添加笔记
                  </button>
                </div>
              ) : null}
            </div>
            {overlayDisplayedNotes.length > 0 ? (
              <div className="floorplan-overlay__note-list">
                {overlayDisplayedNotes.map((noteDraft, noteIndex) => (
                  <article
                    className={`floorplan-overlay__note-card${
                      floorplanOverlayEditing ? " is-editing" : ""
                    }`}
                    key={noteDraft.draftId || noteDraft.note_id || `note-${noteIndex}`}
                  >
                    {floorplanOverlayEditing && noteDraft.note_id ? (
                      <div className="floorplan-overlay__note-header">
                        <div className="floorplan-overlay__note-meta">
                          <strong>{`笔记 ${noteIndex + 1}`}</strong>
                          <span className="floorplan-overlay__context-badge is-linked">
                            {resolveSpotContextLabel(noteDraft.spot_id)}
                          </span>
                        </div>
                        <div className="floorplan-overlay__note-actions">
                          <label className="floorplan-overlay__context-select">
                            <span>点位</span>
                            <select
                              aria-label={`设置笔记点位 ${noteIndex + 1}`}
                              disabled={floorplanEditorBusy}
                              onChange={(event) => {
                                onReassignFloorplanNote(
                                  noteDraft.note_id,
                                  event.target.value || null
                                );
                              }}
                              value={noteDraft.spot_id || ""}
                            >
                              <option value="">未关联</option>
                              {renderSpotOptions()}
                            </select>
                          </label>
                          <label className="floorplan-overlay__context-check">
                            <input
                              aria-label={`选中笔记 ${noteIndex + 1}`}
                              checked={selectedContextItemKeySet.has(
                                buildFloorplanContextSelectionKey("note", noteDraft.note_id)
                              )}
                              onChange={() => {
                                onToggleFloorplanContextSelection("note", noteDraft.note_id);
                              }}
                              type="checkbox"
                            />
                            选中
                          </label>
                          <button
                            aria-label={`删除笔记 ${noteIndex + 1}`}
                            className="floorplan-overlay__note-delete"
                            disabled={floorplanEditorBusy}
                            onClick={() => {
                              onToggleOverlayNoteDelete(noteDraft.note_id);
                            }}
                            type="button"
                          >
                            删除
                          </button>
                        </div>
                      </div>
                    ) : null}
                    {floorplanOverlayEditing && canEditFloorplanNotes ? (
                      <textarea
                        aria-label={`编辑笔记 ${noteIndex + 1}`}
                        className="detail-card__textarea"
                        disabled={floorplanEditorBusy}
                        onChange={(event) => {
                          onOverlayNoteDraftChange(
                            noteDraft.draftId || noteDraft.note_id,
                            "body",
                            event.target.value
                          );
                        }}
                        rows={3}
                        value={noteDraft.body}
                      />
                    ) : (
                      <p className="floorplan-overlay__note-body">{renderValue(noteDraft.body)}</p>
                    )}
                  </article>
                ))}
              </div>
            ) : (
              <p className="detail-inline-note">
                {currentFloorplanSpot ? "当前点位还没有笔记。" : "当前户型还没有点位笔记。"}
              </p>
            )}
          </section>

          <section className="floorplan-overlay__unlinked-content" aria-label="未关联内容">
            <button
              aria-expanded={showUnlinkedFloorplanContent}
              className="floorplan-overlay__unlinked-toggle"
              onClick={onToggleUnlinkedFloorplanContent}
              type="button"
            >
              <strong>未关联内容</strong>
              <span>
                {unlinkedFloorplanPhotos.length} 图 · {unlinkedFloorplanNotes.length} 记
              </span>
            </button>
            {showUnlinkedFloorplanContent ? (
              <div className="floorplan-overlay__unlinked-grid">
                {unlinkedFloorplanPhotos.length > 0 ? (
                  <div className="floorplan-overlay__unlinked-group">
                    <h5>未关联实拍图</h5>
                    <div className="floorplan-overlay__unlinked-photo-grid">
                      {unlinkedFloorplanPhotos.map((photoItem, photoIndex) => {
                        const photoSrc = buildMediaSource(photoItem);
                        if (!photoSrc) {
                          return null;
                        }

                        return (
                          <article
                            className="floorplan-overlay__context-card"
                            key={photoItem.photo_id || `${photoSrc}-${photoIndex}`}
                          >
                            <button
                              aria-label={`查看实拍图 ${buildPhotoTitle(photoItem, photoIndex)}`}
                              className="floorplan-overlay__context-card-preview"
                              onClick={() => {
                                onOpenFloorplanPhotoPreview(
                                  unlinkedFloorplanPhotos,
                                  photoItem.photo_id,
                                  "未关联内容"
                                );
                              }}
                              type="button"
                            >
                              <img
                                alt={`${selectedFloorplan.title} ${buildPhotoTitle(photoItem, photoIndex)}`}
                                className="floorplan-overlay__context-card-image"
                                src={photoSrc}
                              />
                            </button>
                            <div className="floorplan-overlay__context-card-meta">
                              <strong>{buildPhotoTitle(photoItem, photoIndex)}</strong>
                              <span className="floorplan-overlay__context-badge">未关联</span>
                              {floorplanOverlayEditing ? (
                                <>
                                  <label className="floorplan-overlay__context-select">
                                    <span>点位</span>
                                    <select
                                      aria-label={`设置实拍图点位 ${buildPhotoTitle(
                                        photoItem,
                                        photoIndex
                                      )}`}
                                      disabled={floorplanEditorBusy}
                                      onChange={(event) => {
                                        onReassignFloorplanPhoto(
                                          photoItem.photo_id,
                                          event.target.value || null
                                        );
                                      }}
                                      value={photoItem.spot_id || ""}
                                    >
                                      <option value="">未关联</option>
                                      {renderSpotOptions()}
                                    </select>
                                  </label>
                                  <label className="floorplan-overlay__context-check">
                                    <input
                                      aria-label={`选中实拍图 ${buildPhotoTitle(
                                        photoItem,
                                        photoIndex
                                      )}`}
                                      checked={selectedContextItemKeySet.has(
                                        buildFloorplanContextSelectionKey("photo", photoItem.photo_id)
                                      )}
                                      onChange={() => {
                                        onToggleFloorplanContextSelection("photo", photoItem.photo_id);
                                      }}
                                      type="checkbox"
                                    />
                                    选中
                                  </label>
                                </>
                              ) : null}
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {unlinkedFloorplanNotes.length > 0 ? (
                  <div className="floorplan-overlay__unlinked-group">
                    <h5>未关联笔记</h5>
                    <div className="floorplan-overlay__note-list">
                      {unlinkedFloorplanNotes.map((noteDraft, noteIndex) => (
                        <article
                          className={`floorplan-overlay__note-card${
                            floorplanOverlayEditing ? " is-editing" : ""
                          }`}
                          key={noteDraft.draftId || noteDraft.note_id || `unlinked-note-${noteIndex}`}
                        >
                          {floorplanOverlayEditing && noteDraft.note_id ? (
                            <div className="floorplan-overlay__note-header">
                              <div className="floorplan-overlay__note-meta">
                                <strong>{`未关联笔记 ${noteIndex + 1}`}</strong>
                                <span className="floorplan-overlay__context-badge">未关联</span>
                              </div>
                              <div className="floorplan-overlay__note-actions">
                                <label className="floorplan-overlay__context-select">
                                  <span>点位</span>
                                  <select
                                    aria-label={`设置未关联笔记点位 ${noteIndex + 1}`}
                                    disabled={floorplanEditorBusy}
                                    onChange={(event) => {
                                      onReassignFloorplanNote(
                                        noteDraft.note_id,
                                        event.target.value || null
                                      );
                                    }}
                                    value={noteDraft.spot_id || ""}
                                  >
                                    <option value="">未关联</option>
                                    {renderSpotOptions()}
                                  </select>
                                </label>
                                <label className="floorplan-overlay__context-check">
                                  <input
                                    aria-label={`选中未关联笔记 ${noteIndex + 1}`}
                                    checked={selectedContextItemKeySet.has(
                                      buildFloorplanContextSelectionKey("note", noteDraft.note_id)
                                    )}
                                    onChange={() => {
                                      onToggleFloorplanContextSelection("note", noteDraft.note_id);
                                    }}
                                    type="checkbox"
                                  />
                                  选中
                                </label>
                                <button
                                  aria-label={`删除未关联笔记 ${noteIndex + 1}`}
                                  className="floorplan-overlay__note-delete"
                                  disabled={floorplanEditorBusy}
                                  onClick={() => {
                                    onToggleOverlayNoteDelete(noteDraft.note_id);
                                  }}
                                  type="button"
                                >
                                  删除
                                </button>
                              </div>
                            </div>
                          ) : null}
                          {floorplanOverlayEditing && canEditFloorplanNotes ? (
                            <textarea
                              aria-label={`编辑未关联笔记 ${noteIndex + 1}`}
                              className="detail-card__textarea"
                              disabled={floorplanEditorBusy}
                              onChange={(event) => {
                                onOverlayNoteDraftChange(
                                  noteDraft.draftId || noteDraft.note_id,
                                  "body",
                                  event.target.value
                                );
                              }}
                              rows={3}
                              value={noteDraft.body}
                            />
                          ) : (
                            <p className="floorplan-overlay__note-body">{renderValue(noteDraft.body)}</p>
                          )}
                        </article>
                      ))}
                    </div>
                  </div>
                ) : null}

                {!hasUnlinkedFloorplanContent ? (
                  <p className="detail-inline-note">当前没有未关联内容。</p>
                ) : null}
              </div>
            ) : null}
          </section>
          {canEditFloorplanNotes ? (
            <div className="floorplan-overlay__note-composer">
              <textarea
                aria-label="新增户型笔记"
                className="detail-card__textarea"
                disabled={floorplanEditorBusy || !selectedFloorplanId}
                onChange={(event) => {
                  onNewFloorplanNoteBodyChange(event.target.value);
                }}
                placeholder="补充现场观察、户型优缺点、价格判断…"
                rows={2}
                value={newFloorplanNoteBody}
              />
              <div className="floorplan-overlay__note-composer-actions">
                <p className="detail-inline-note">
                  新增笔记会直接落盘；
                  {selectedFloorplanSpotId
                    ? `默认挂到当前点位：${selectedFloorplanSpotContextLabel}。`
                    : "未选点位时会保持未关联。"}
                </p>
              </div>
            </div>
          ) : null}
        </div>
      </section>
    </div>
  );
}

import { useEffect, useMemo } from "react";
import { createPortal } from "react-dom";
import {
  buildBuildingAreaSummary,
  buildBuildingFloorSpanLabel,
  buildBuildingRoomCounts,
  buildBuildingRoomMatrix,
  getProjectBuildingsWithSales,
  normalizeBuildingDisplayName
} from "../lib/projectBuildingSummary.js";

function renderOverlay(children) {
  if (typeof document === "undefined") {
    return children;
  }

  return createPortal(children, document.body);
}

function buildBuildingSalesStatItems(building) {
  const counts = buildBuildingRoomCounts(building);
  return [
    {
      key: "available",
      label: "在售",
      tone: "is-available",
      value: counts.available
    },
    {
      key: "pending",
      label: "锁定",
      tone: "is-pending",
      value: counts.pending
    },
    {
      key: "sold",
      label: "已售",
      tone: "is-sold",
      value: counts.sold
    },
    ...(counts.unknown > 0
      ? [
          {
            key: "unknown",
            label: "待核",
            tone: "is-unknown",
            value: counts.unknown
          }
        ]
      : [])
  ];
}

function buildBuildingSummaryLine(building, matrix) {
  const parts = [
    matrix.unitCount > 0 ? `${matrix.unitCount} 单元` : null,
    buildBuildingFloorSpanLabel(building),
    matrix.roomCount > 0 ? `${matrix.roomCount} 套` : null,
    buildBuildingAreaSummary(building)
  ].filter(Boolean);

  return parts.join(" · ");
}

function buildEditedRoomStatusColor(statusCode) {
  if (statusCode === "available") {
    return "#33CC00";
  }
  if (statusCode === "sold") {
    return "#FF0000";
  }
  return null;
}

function applyRoomDraftsToBuilding(building, draftStatusByRoomId) {
  if (!building || !Array.isArray(building?.rooms)) {
    return building;
  }
  if (!draftStatusByRoomId || Object.keys(draftStatusByRoomId).length === 0) {
    return building;
  }

  let changed = false;
  const rooms = building.rooms.map((room) => {
    const buildingRoomId = String(room?.building_room_id || "").trim();
    const draftStatusCode = buildingRoomId ? draftStatusByRoomId[buildingRoomId] : null;
    if (!draftStatusCode) {
      return room;
    }
    changed = true;
    return {
      ...room,
      status_code: draftStatusCode,
      status_color: buildEditedRoomStatusColor(draftStatusCode)
    };
  });

  return changed
    ? {
        ...building,
        rooms
      }
    : building;
}

export function BuildingSalesOverlay({
  compactViewport = false,
  editor = null,
  onClose = null,
  onSelectRoom = null,
  onSelectBuilding = null,
  project = null,
  selectedBuildingId = null
}) {
  const salesBuildings = getProjectBuildingsWithSales(project);
  const selectedBuilding =
    salesBuildings.find((building) => building.building_id === selectedBuildingId) ||
    null;
  const displayBuilding = useMemo(
    () =>
      applyRoomDraftsToBuilding(selectedBuilding, editor?.draftStatusByRoomId || null),
    [editor?.draftStatusByRoomId, selectedBuilding]
  );
  const matrix = buildBuildingRoomMatrix(displayBuilding);
  const isEditing = Boolean(editor?.enabled);
  const editorBusy = Boolean(editor?.loading);

  useEffect(() => {
    if (!selectedBuilding) {
      return undefined;
    }

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        onClose?.();
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => {
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [onClose, selectedBuilding]);

  if (!project || !selectedBuilding || salesBuildings.length === 0) {
    return null;
  }

  return renderOverlay(
    <div
      aria-label="楼栋销售卡片"
      aria-modal="true"
      className="floorplan-overlay building-sales-overlay"
      onClick={() => {
        onClose?.();
      }}
      role="dialog"
    >
      <div
        className={`building-sales-overlay__content${
          compactViewport ? " building-sales-overlay__content--compact" : ""
        }`}
        onClick={(event) => {
          event.stopPropagation();
        }}
      >
        <div className="building-sales-overlay__header">
          <div className="building-sales-overlay__header-main">
            <p className="detail-card__eyebrow">楼栋销售</p>
            <div className="building-sales__tabs" aria-label="楼栋切换">
              {salesBuildings.map((building) => {
                const displayName = normalizeBuildingDisplayName(project, building);
                const isSelected = selectedBuilding.building_id === building.building_id;
                return (
                  <button
                    aria-pressed={isSelected}
                    className={`building-sales__tab${isSelected ? " is-selected" : ""}`}
                    key={building.building_id || displayName}
                    onClick={() => {
                      onSelectBuilding?.(building, project);
                    }}
                    type="button"
                  >
                    {displayName}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="building-sales-overlay__header-actions">
            {editor ? (
              <>
                {isEditing ? (
                  <button
                    className="detail-card__tool-button"
                    disabled={editorBusy}
                    onClick={() => {
                      editor.onSave?.();
                    }}
                    type="button"
                  >
                    {editorBusy ? "保存中…" : "保存"}
                  </button>
                ) : null}
                <button
                  className="detail-card__tool-button"
                  disabled={editorBusy || (!isEditing && editor?.canEnterEditMode === false)}
                  onClick={() => {
                    if (isEditing) {
                      editor.onExitEditMode?.();
                      return;
                    }
                    editor.onEnterEditMode?.();
                  }}
                  type="button"
                >
                  {isEditing ? "退出编辑" : "编辑"}
                </button>
              </>
            ) : null}
            <button
              aria-label="关闭楼栋销售卡片"
              className="floorplan-overlay__close"
              onClick={() => {
                onClose?.();
              }}
              type="button"
            >
              关闭
            </button>
          </div>
        </div>

        <div className="building-sales">
          <div className="building-sales__panel">
            <div className="building-sales__panel-header">
              <div className="building-sales__panel-copy">
                <p className="building-sales__eyebrow">当前楼栋</p>
                <h4>{normalizeBuildingDisplayName(project, selectedBuilding)}</h4>
                <p className="building-sales__summary">
                  {buildBuildingSummaryLine(displayBuilding, matrix) || "已有楼栋销售数据"}
                </p>
              </div>
              <div className="building-sales__stats" aria-label="楼栋销售统计">
                {buildBuildingSalesStatItems(displayBuilding).map((item) => (
                  <div className={`building-sales__stat ${item.tone}`} key={item.key}>
                    <strong>{item.value}</strong>
                    <span>{item.label}</span>
                  </div>
                ))}
              </div>
            </div>
            {isEditing ? (
              <p className="detail-inline-note">编辑模式：点击房号切换在售 / 已售。</p>
            ) : null}
            {editor?.error ? (
              <p className="detail-inline-note detail-inline-note--error">
                {editor.error.message}
              </p>
            ) : null}

            {matrix.rows.length > 0 && matrix.columns.length > 0 ? (
              <div className="building-sales__table-shell">
                <table aria-label="楼栋销售信息表" className="building-sales__table">
                  <thead>
                    <tr>
                      <th className="building-sales__table-floor-head" scope="col">
                        楼层
                      </th>
                      {matrix.columns.map((column) => (
                        <th key={column.key} scope="col">
                          <div className="building-sales__column-head">
                            <span className="building-sales__column-unit">
                              {column.unitLabel}
                            </span>
                            <strong className="building-sales__column-room">
                              {column.roomLabel}
                            </strong>
                            {column.areaLabel ? (
                              <span className="building-sales__column-area">
                                {column.areaLabel}
                              </span>
                            ) : null}
                          </div>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {matrix.rows.map((row) => (
                      <tr key={row.key}>
                        <th className="building-sales__floor-label" scope="row">
                          {row.floorLabel}
                        </th>
                        {row.cells.map((cell, index) =>
                          cell ? (
                            <td key={`${row.key}:${matrix.columns[index].key}`}>
                              <button
                                aria-label={cell.accessibilityLabel}
                                className={`building-sales__cell ${cell.statusTone}${
                                  onSelectRoom || isEditing ? " is-actionable" : ""
                                }`}
                                onClick={() => {
                                  if (isEditing) {
                                    editor?.onToggleRoomStatus?.(
                                      cell.rawRoom || cell,
                                      selectedBuilding,
                                      project
                                    );
                                    return;
                                  }
                                  onSelectRoom?.(cell.rawRoom || cell, selectedBuilding, project);
                                }}
                                type="button"
                              >
                                <strong className="building-sales__cell-room">
                                  {cell.roomNo || "--"}
                                </strong>
                                {cell.isAreaVariant ? (
                                  <span className="building-sales__cell-area">
                                    {cell.areaLabel}
                                  </span>
                                ) : null}
                              </button>
                            </td>
                          ) : (
                            <td key={`${row.key}:${matrix.columns[index].key}`}>
                              <div className="building-sales__cell is-empty" />
                            </td>
                          )
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="detail-inline-note">当前楼栋还没有可展示的房源矩阵数据。</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

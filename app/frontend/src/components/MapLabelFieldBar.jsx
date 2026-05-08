import { MAP_LABEL_FIELD_DEFINITIONS, MAX_MAP_LABEL_FIELDS } from "../lib/projectMapLabels.js";

export function MapLabelFieldBar({
  heading = "地图标注",
  labelFields,
  onToggleProjectBuilding,
  onToggleDistrictBoundary,
  onToggleProjectBoundary,
  onToggleField,
  showProjectBuilding = true,
  showDistrictBoundary = true,
  showProjectBoundary = true,
  variant = "card"
}) {
  const toolbar = variant === "toolbar";
  const compact = variant === "compact";
  const groupedRows = compact || toolbar;
  const boundaryButtons = [
    onToggleDistrictBoundary
      ? {
          active: showDistrictBoundary,
          key: "district-boundary",
          label: "区域边界",
          onClick: onToggleDistrictBoundary
        }
      : null,
    onToggleProjectBoundary
      ? {
          active: showProjectBoundary,
          key: "project-boundary",
          label: "小区范围",
          onClick: onToggleProjectBoundary
        }
      : null,
    onToggleProjectBuilding
      ? {
          active: showProjectBuilding,
          key: "project-building",
          label: "楼栋信息",
          onClick: onToggleProjectBuilding
        }
      : null
  ].filter(Boolean);
  const fieldButtons = MAP_LABEL_FIELD_DEFINITIONS.map((field) => ({
    active: labelFields.includes(field.key),
    key: field.key,
    label: field.label,
    onClick: () => {
      onToggleField(field.key);
    }
  }));

  return (
    <section
      className={`map-label-bar${toolbar ? " map-label-bar--toolbar" : ""}${
        compact ? " map-label-bar--compact" : ""
      }`}
      aria-label="地图标注字段"
    >
      {compact ? null : (
        <div className="map-label-bar__header">
          <div>
            <strong>{heading}</strong>
            {toolbar ? null : (
              <p>项目名固定显示，下面最多再选 {MAX_MAP_LABEL_FIELDS} 项。</p>
            )}
          </div>
        </div>
      )}
      {groupedRows ? (
        <div
          className={`map-label-bar__options${compact ? " map-label-bar__options--compact" : ""}`}
        >
          {boundaryButtons.length > 0 ? (
            <div className="map-label-bar__options-row">
              {boundaryButtons.map((button) => (
                <button
                  className={`map-label-pill${button.active ? " is-active" : ""}`}
                  key={button.key}
                  onClick={button.onClick}
                  type="button"
                >
                  {button.label}
                </button>
              ))}
            </div>
          ) : null}
          <div className="map-label-bar__options-row">
            {fieldButtons.map((button) => (
              <button
                className={`map-label-pill${button.active ? " is-active" : ""}`}
                key={button.key}
                onClick={button.onClick}
                type="button"
              >
                {button.label}
              </button>
            ))}
          </div>
        </div>
      ) : (
        <div className="map-label-bar__options">
          {boundaryButtons.map((button) => (
            <button
              className={`map-label-pill${button.active ? " is-active" : ""}`}
              key={button.key}
              onClick={button.onClick}
              type="button"
            >
              {button.label}
            </button>
          ))}
          {fieldButtons.map((button) => (
            <button
              className={`map-label-pill${button.active ? " is-active" : ""}`}
              key={button.key}
              onClick={button.onClick}
              type="button"
            >
              {button.label}
            </button>
          ))}
        </div>
      )}
    </section>
  );
}

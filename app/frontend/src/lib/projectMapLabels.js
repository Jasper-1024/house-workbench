import { formatProjectFinishDisplay } from "./projectFinishDisplay.js";
import { buildCompactProjectSalesHeadline } from "./projectBuildingSummary.js";

export const MAP_LABEL_FIELD_DEFINITIONS = [
  {
    key: "priceUnit",
    label: "单价",
    read(project) {
      return project.price_unit_text ?? "";
    }
  },
  {
    key: "priceTotal",
    label: "成交率",
    read(project) {
      return buildCompactProjectSalesHeadline(project);
    }
  },
  {
    key: "finishYear",
    label: "交付",
    read(project) {
      return formatProjectFinishDisplay(project, "交付");
    }
  },
  {
    key: "saleStatus",
    label: "销售状态",
    read(project) {
      return project.sale_status ?? "";
    }
  }
];

export const MAX_MAP_LABEL_FIELDS = 2;
export const DEFAULT_MAP_LABEL_FIELDS = ["priceUnit", "finishYear"];

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function normalizeMapLabelFields(fieldKeys, maxFields = MAX_MAP_LABEL_FIELDS) {
  const allowed = new Set(MAP_LABEL_FIELD_DEFINITIONS.map((field) => field.key));
  return Array.from(new Set(fieldKeys.filter((fieldKey) => allowed.has(fieldKey)))).slice(
    -maxFields
  );
}

export function toggleMapLabelField(fieldKeys, fieldKey, maxFields = MAX_MAP_LABEL_FIELDS) {
  const normalized = normalizeMapLabelFields(fieldKeys, maxFields);
  if (normalized.includes(fieldKey)) {
    return normalized.filter((currentFieldKey) => currentFieldKey !== fieldKey);
  }

  return normalizeMapLabelFields([...normalized, fieldKey], maxFields);
}

export function getProjectMapLabelItems(project, fieldKeys) {
  const normalized = normalizeMapLabelFields(fieldKeys);
  return normalized
    .map((fieldKey) =>
      MAP_LABEL_FIELD_DEFINITIONS.find((field) => field.key === fieldKey)
    )
    .filter(Boolean)
    .map((field) => field.read(project))
    .filter((value) => value !== null && value !== undefined && value !== "");
}

export function createProjectMarkerContent(project, {
  labelFields = DEFAULT_MAP_LABEL_FIELDS,
  selected = false
} = {}) {
  const secondaryItems = getProjectMapLabelItems(project, labelFields);

  return [
    '<span class="project-marker project-marker--official',
    selected ? " is-selected" : "",
    '">',
    '<span class="project-marker__pin"><span class="project-marker__dot"></span></span>',
    '<span class="project-marker__label">',
    `<strong class="project-marker__title">${escapeHtml(project.display_name ?? "未命名项目")}</strong>`,
    secondaryItems.length > 0
      ? `<span class="project-marker__meta">${escapeHtml(secondaryItems.join(" · "))}</span>`
      : "",
    "</span>",
    "</span>"
  ].join("");
}

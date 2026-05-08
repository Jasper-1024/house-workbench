import {
  DECISION_TAG_FILTER_OPTIONS,
  normalizeDecisionTagCounts,
  resolveDecisionTagLabel
} from "./floorplanDecisionTags.js";

export const DEFAULT_PROJECT_FILTERS = {
  decisionTag: "all",
  district: "all",
  finishYear: "all",
  priceUnitMax: "",
  priceUnitMin: "",
  searchQuery: "",
  saleStatus: "all"
};

function isBlank(value) {
  return value === null || value === undefined || value === "";
}

function toComparableNumber(value) {
  if (isBlank(value)) {
    return null;
  }

  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function normalizeSearchText(value) {
  if (isBlank(value)) {
    return "";
  }

  return String(value).trim().toLocaleLowerCase("zh-CN");
}

function buildProjectSearchHaystack(project) {
  return [
    project.display_name,
    project.fang_alias,
    project.address,
    project.district,
    project.sale_status,
    project.developer_name,
    project.developer,
    project.house_type_text
  ]
    .filter((value) => !isBlank(value))
    .join(" ")
    .toLocaleLowerCase("zh-CN");
}

export function buildProjectFilterOptions(projects) {
  const districtOptions = new Set();
  const finishYearOptions = new Set();
  const saleStatusOptions = new Set();

  projects.forEach((project) => {
    if (!isBlank(project.district)) {
      districtOptions.add(String(project.district));
    }
    if (!isBlank(project.sale_status)) {
      saleStatusOptions.add(String(project.sale_status));
    }

    const finishYear = toComparableNumber(project.finish_year);
    if (finishYear !== null) {
      finishYearOptions.add(finishYear);
    }
  });

  return {
    decisionTags: DECISION_TAG_FILTER_OPTIONS,
    districts: Array.from(districtOptions).sort((left, right) =>
      left.localeCompare(right, "zh-CN")
    ),
    finishYears: Array.from(finishYearOptions).sort((left, right) => left - right),
    saleStatuses: Array.from(saleStatusOptions).sort((left, right) =>
      left.localeCompare(right, "zh-CN")
    )
  };
}

export function applyProjectFilters(projects, filters) {
  const normalizedFilters = {
    ...DEFAULT_PROJECT_FILTERS,
    ...(filters || {})
  };
  const minPrice = toComparableNumber(normalizedFilters.priceUnitMin);
  const maxPrice = toComparableNumber(normalizedFilters.priceUnitMax);
  const searchQuery = normalizeSearchText(normalizedFilters.searchQuery);

  return projects.filter((project) => {
    if (
      searchQuery &&
      !buildProjectSearchHaystack(project).includes(searchQuery)
    ) {
      return false;
    }
    if (
      normalizedFilters.district !== "all" &&
      project.district !== normalizedFilters.district
    ) {
      return false;
    }
    if (
      normalizedFilters.saleStatus !== "all" &&
      project.sale_status !== normalizedFilters.saleStatus
    ) {
      return false;
    }
    if (
      normalizedFilters.finishYear !== "all" &&
      String(project.finish_year ?? "") !== String(normalizedFilters.finishYear)
    ) {
      return false;
    }
    if (normalizedFilters.decisionTag !== "all") {
      const decisionTagCounts = normalizeDecisionTagCounts(project.decision_tag_counts);
      if ((decisionTagCounts[normalizedFilters.decisionTag] || 0) <= 0) {
        return false;
      }
    }

    const price = toComparableNumber(project.price_unit_yuan_per_sqm);
    if (minPrice !== null && (price === null || price < minPrice)) {
      return false;
    }
    if (maxPrice !== null && (price === null || price > maxPrice)) {
      return false;
    }

    return true;
  });
}

export function buildActiveFilterChips(filters) {
  const normalizedFilters = {
    ...DEFAULT_PROJECT_FILTERS,
    ...(filters || {})
  };
  const chips = [];

  if (!isBlank(normalizedFilters.searchQuery)) {
    chips.push({
      key: "searchQuery",
      label: "搜索",
      value: String(normalizedFilters.searchQuery)
    });
  }
  if (normalizedFilters.district !== "all") {
    chips.push({
      key: "district",
      label: "区域",
      value: normalizedFilters.district
    });
  }
  if (normalizedFilters.saleStatus !== "all") {
    chips.push({
      key: "saleStatus",
      label: "销售状态",
      value: normalizedFilters.saleStatus
    });
  }
  if (normalizedFilters.decisionTag !== "all") {
    chips.push({
      key: "decisionTag",
      label: "户型标记",
      value: resolveDecisionTagLabel(normalizedFilters.decisionTag)
    });
  }
  if (normalizedFilters.finishYear !== "all") {
    chips.push({
      key: "finishYear",
      label: "交付年份",
      value: String(normalizedFilters.finishYear)
    });
  }
  if (!isBlank(normalizedFilters.priceUnitMin)) {
    chips.push({
      key: "priceUnitMin",
      label: "单价下限",
      value: `${normalizedFilters.priceUnitMin} 元/㎡`
    });
  }
  if (!isBlank(normalizedFilters.priceUnitMax)) {
    chips.push({
      key: "priceUnitMax",
      label: "单价上限",
      value: `${normalizedFilters.priceUnitMax} 元/㎡`
    });
  }

  return chips;
}

export function clearProjectFilter(filters, key) {
  if (!(key in filters)) {
    return filters;
  }

  return {
    ...filters,
    [key]: DEFAULT_PROJECT_FILTERS[key]
  };
}

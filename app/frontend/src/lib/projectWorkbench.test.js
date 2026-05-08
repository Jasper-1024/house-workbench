import { describe, expect, it } from "vitest";
import { DECISION_TAG_FILTER_OPTIONS } from "./floorplanDecisionTags.js";
import {
  DEFAULT_PROJECT_FILTERS,
  applyProjectFilters,
  buildActiveFilterChips,
  buildProjectFilterOptions,
  clearProjectFilter
} from "./projectWorkbench.js";

const projects = [
  {
    address: "南开区测试地址",
    district: "南开区",
    display_name: "格调春天",
    fang_alias: "春熙花园",
    finish_year: 2027,
    price_unit_yuan_per_sqm: 35000,
    project_id: "project-1",
    sale_status: "在售",
    decision_tag_counts: {
      follow: 0,
      important: 0,
      sprint: 0
    }
  },
  {
    address: "河东区测试地址",
    district: "河东区",
    display_name: "中海项目二",
    fang_alias: "誉东苑,海河府",
    finish_year: 2028,
    price_unit_yuan_per_sqm: 42000,
    project_id: "project-2",
    sale_status: "待售",
    decision_tag_counts: {
      follow: 1,
      important: 2,
      sprint: 0
    }
  }
];

describe("projectWorkbench", () => {
  it("builds sorted filter options from the loaded project list", () => {
    expect(buildProjectFilterOptions(projects)).toEqual({
      decisionTags: DECISION_TAG_FILTER_OPTIONS,
      districts: ["河东区", "南开区"],
      finishYears: [2027, 2028],
      saleStatuses: ["待售", "在售"]
    });
  });

  it("filters the project list with combined local conditions", () => {
    expect(
      applyProjectFilters(projects, {
        decisionTag: "important",
        district: "河东区",
        finishYear: "2028",
        priceUnitMax: "43000",
        priceUnitMin: "40000",
        searchQuery: "中海",
        saleStatus: "待售"
      })
    ).toEqual([projects[1]]);
  });

  it("builds removable active-filter chips and clears a single chip", () => {
    const filters = {
      decisionTag: "important",
      district: "河东区",
      finishYear: "2028",
      priceUnitMax: "",
      priceUnitMin: "40000",
      searchQuery: "中海",
      saleStatus: "待售"
    };

    expect(buildActiveFilterChips(filters)).toEqual([
      { key: "searchQuery", label: "搜索", value: "中海" },
      { key: "district", label: "区域", value: "河东区" },
      { key: "saleStatus", label: "销售状态", value: "待售" },
      { key: "decisionTag", label: "户型标记", value: "重点" },
      { key: "finishYear", label: "交付年份", value: "2028" },
      { key: "priceUnitMin", label: "单价下限", value: "40000 元/㎡" }
    ]);

    expect(clearProjectFilter(filters, "district")).toEqual({
      ...filters,
      district: DEFAULT_PROJECT_FILTERS.district
    });
  });

  it("matches free-text search against project names and addresses", () => {
    expect(
      applyProjectFilters(projects, {
        ...DEFAULT_PROJECT_FILTERS,
        searchQuery: "测试地址"
      })
    ).toEqual(projects);

    expect(
      applyProjectFilters(projects, {
        ...DEFAULT_PROJECT_FILTERS,
        searchQuery: "春天"
      })
    ).toEqual([projects[0]]);

    expect(
      applyProjectFilters(projects, {
        ...DEFAULT_PROJECT_FILTERS,
        searchQuery: "海河府"
      })
    ).toEqual([projects[1]]);
  });

  it("filters projects by aggregated floorplan decision-tag counts", () => {
    expect(
      applyProjectFilters(projects, {
        ...DEFAULT_PROJECT_FILTERS,
        decisionTag: "follow"
      })
    ).toEqual([projects[1]]);
  });
});

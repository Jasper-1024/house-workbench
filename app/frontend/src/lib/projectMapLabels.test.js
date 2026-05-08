import { describe, expect, it } from "vitest";
import {
  DEFAULT_MAP_LABEL_FIELDS,
  createProjectMarkerContent,
  getProjectMapLabelItems,
  normalizeMapLabelFields,
  toggleMapLabelField
} from "./projectMapLabels.js";

const project = {
  display_name: "项目一",
  finish_date: "2027-06-30",
  finish_year: 2027,
  price_total_text: "300-500万元/套",
  price_unit_text: "35000元/㎡",
  sales_available_room_count: 230,
  sales_pending_room_count: 0,
  sales_sold_room_count: 252,
  sales_total_room_count: 482,
  sales_sold_rate_percent: 52,
  sales_unknown_room_count: 0,
  sale_status: "在售"
};

describe("projectMapLabels", () => {
  it("normalizes field selections and keeps only valid recent fields", () => {
    expect(
      normalizeMapLabelFields(["invalid", "priceUnit", "priceUnit", "finishYear", "saleStatus"])
    ).toEqual(["finishYear", "saleStatus"]);
  });

  it("toggles compact label field selections", () => {
    expect(toggleMapLabelField(DEFAULT_MAP_LABEL_FIELDS, "saleStatus")).toEqual([
      "finishYear",
      "saleStatus"
    ]);
    expect(toggleMapLabelField(DEFAULT_MAP_LABEL_FIELDS, "priceUnit")).toEqual([
      "finishYear"
    ]);
  });

  it("reads compact label items and renders marker html", () => {
    expect(getProjectMapLabelItems(project, ["priceUnit", "finishYear"])).toEqual([
      "35000元/㎡",
      "2027.06 交付"
    ]);
    expect(getProjectMapLabelItems(project, ["priceTotal"])).toEqual(["230/482 52%"]);

    const html = createProjectMarkerContent(project, {
      labelFields: ["priceTotal", "saleStatus"],
      selected: true
    });

    expect(html).toContain("项目一");
    expect(html).toContain("230/482 52% · 在售");
    expect(html).toContain("is-selected");
  });
});

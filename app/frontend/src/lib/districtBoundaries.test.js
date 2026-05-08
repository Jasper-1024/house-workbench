import { describe, expect, it } from "vitest";
import {
  getDistrictBoundaryFeature,
  SUPPORTED_DISTRICT_BOUNDARY_NAMES
} from "./districtBoundaries.js";

describe("districtBoundaries", () => {
  it("exposes the six supported Tianjin urban districts", () => {
    expect(SUPPORTED_DISTRICT_BOUNDARY_NAMES).toEqual([
      "和平区",
      "河东区",
      "河西区",
      "南开区",
      "河北区",
      "红桥区"
    ]);
  });

  it("returns the matching offline boundary feature by district name", () => {
    const feature = getDistrictBoundaryFeature("河东区");

    expect(feature).not.toBeNull();
    expect(feature?.properties).toMatchObject({
      adcode: "120102",
      coord_system: "GCJ-02",
      name: "河东区"
    });
    expect(feature?.geometry?.type).toBe("MultiPolygon");
  });

  it("returns null for all or unsupported districts", () => {
    expect(getDistrictBoundaryFeature("all")).toBeNull();
    expect(getDistrictBoundaryFeature("滨海新区")).toBeNull();
    expect(getDistrictBoundaryFeature("")).toBeNull();
  });
});

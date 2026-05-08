import { describe, expect, it } from "vitest";
import { readAmapPoiSearchConfig, readAmapSdkConfig } from "./amapSdkConfig.js";

describe("readAmapSdkConfig", () => {
  it("returns key configuration when both required env vars are present", () => {
    expect(
      readAmapSdkConfig({
        VITE_AMAP_KEY: "demo-key",
        VITE_AMAP_SECURITY_JS_CODE: "demo-security"
      })
    ).toEqual({
      key: "demo-key",
      securityJsCode: "demo-security"
    });
  });

  it("throws a clear error when required env vars are missing", () => {
    expect(() => readAmapSdkConfig({ VITE_AMAP_KEY: "demo-key" })).toThrow(
      "缺少高德官方配置"
    );
  });
});

describe("readAmapPoiSearchConfig", () => {
  it("defaults to a generic map search when no city is configured", () => {
    expect(readAmapPoiSearchConfig({})).toEqual({
      city: null,
      cityLimit: false
    });
  });

  it("uses the configured city and defaults cityLimit to true", () => {
    expect(
      readAmapPoiSearchConfig({
        VITE_AMAP_POI_SEARCH_CITY: "120000"
      })
    ).toEqual({
      city: "120000",
      cityLimit: true
    });
  });

  it("honors an explicit citylimit override", () => {
    expect(
      readAmapPoiSearchConfig({
        VITE_AMAP_POI_SEARCH_CITY: "上海",
        VITE_AMAP_POI_SEARCH_CITY_LIMIT: "false"
      })
    ).toEqual({
      city: "上海",
      cityLimit: false
    });
  });
});

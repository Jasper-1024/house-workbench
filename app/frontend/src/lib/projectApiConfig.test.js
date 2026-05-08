import { describe, expect, it } from "vitest";
import {
  DEFAULT_PROJECT_API_BASE_URL,
  readProjectApiConfig
} from "./projectApiConfig.js";

describe("readProjectApiConfig", () => {
  it("uses the default backend url when env is not set", () => {
    expect(readProjectApiConfig({})).toEqual({
      baseUrl: DEFAULT_PROJECT_API_BASE_URL
    });
  });

  it("normalizes a configured backend url", () => {
    expect(
      readProjectApiConfig({
        VITE_API_BASE_URL: "http://localhost:8010/"
      })
    ).toEqual({
      baseUrl: "http://localhost:8010"
    });
  });

  it("accepts a root-relative deployment api base", () => {
    expect(
      readProjectApiConfig({
        VITE_API_BASE_URL: "/api/"
      })
    ).toEqual({
      baseUrl: "/api"
    });
  });

  it("throws for an invalid backend url", () => {
    expect(() =>
      readProjectApiConfig({
        VITE_API_BASE_URL: "::not-a-url::"
      })
    ).toThrow("项目 API 配置无效");
  });
});

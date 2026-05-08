import { describe, expect, it, vi } from "vitest";
import demoProjects from "../data/phase2-demo-projects.json";
import {
  summarizeProjectDataset,
  validateProjectDataset
} from "./projectData.js";

describe("validateProjectDataset", () => {
  it("accepts the current 13-project demo dataset", () => {
    const projects = validateProjectDataset(demoProjects);

    expect(projects).toHaveLength(13);
    expect(projects[0]).toMatchObject({
      display_name: expect.any(String),
      latitude_gcj02: expect.any(Number),
      longitude_gcj02: expect.any(Number)
    });
  });

  it("filters out projects with missing GCJ-02 coordinates while keeping valid rows", () => {
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => {});

    const projects = validateProjectDataset([
      {
        display_name: "有效项目",
        latitude_gcj02: 39.1,
        longitude_gcj02: 117.2
      },
      {
        display_name: "测试项目",
        latitude_gcj02: null,
        longitude_gcj02: 117.2
      }
    ]);

    expect(projects).toHaveLength(1);
    expect(projects[0]).toMatchObject({
      display_name: "有效项目",
      latitude_gcj02: 39.1,
      longitude_gcj02: 117.2
    });
    expect(consoleErrorSpy).toHaveBeenCalledWith(
      expect.stringContaining("项目「测试项目」缺少合法的 GCJ-02 坐标")
    );

    consoleErrorSpy.mockRestore();
  });

  it("summarizes project and district counts", () => {
    expect(summarizeProjectDataset(validateProjectDataset(demoProjects))).toEqual({
      districtCount: 7,
      projectCount: 13
    });
  });
});

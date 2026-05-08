import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useProjectDetailCache } from "./projectDetailCache.js";

describe("useProjectDetailCache", () => {
  it("keeps one authoritative detail snapshot across apply, update, refresh, and remove", async () => {
    const env = {
      VITE_API_BASE_URL: "http://127.0.0.1:8010"
    };
    const loadProjectDetail = vi.fn(async (projectId, options) => ({
      project_id: projectId,
      display_name: "刷新后项目",
      edit_revision: 2,
      media: {
        floorplans: [
          {
            floorplan_id: "floorplan-1",
            edit_revision: 7
          }
        ]
      },
      options
    }));

    const { result } = renderHook(() =>
      useProjectDetailCache({
        env,
        loadProjectDetail
      })
    );

    act(() => {
      result.current.applyProjectDetailPayload({
        project_id: "project-1",
        display_name: "初始项目",
        edit_revision: 1,
        media: {
          floorplans: [
            {
              floorplan_id: "floorplan-1",
              edit_revision: 4
            }
          ]
        }
      });
    });

    expect(result.current.projectDetailsById["project-1"]).toEqual(
      expect.objectContaining({
        display_name: "初始项目"
      })
    );
    expect(result.current.getProjectDetail("project-1")).toEqual(
      expect.objectContaining({
        display_name: "初始项目"
      })
    );
    expect(result.current.hasProjectDetail("project-1")).toBe(true);
    expect(result.current.resolveProjectExpectedRevision("project-1")).toBe(1);
    expect(
      result.current.resolveFloorplanExpectedRevision("project-1", "floorplan-1")
    ).toBe(4);

    act(() => {
      result.current.updateProjectDetail("project-1", (current) => ({
        ...current,
        display_name: "本地更新后项目"
      }));
    });

    expect(result.current.getProjectDetail("project-1")).toEqual(
      expect.objectContaining({
        display_name: "本地更新后项目"
      })
    );

    await act(async () => {
      await result.current.refreshProjectDetailById("project-1");
    });

    expect(loadProjectDetail).toHaveBeenCalledWith("project-1", { env });
    expect(result.current.getProjectDetail("project-1")).toEqual(
      expect.objectContaining({
        display_name: "刷新后项目",
        edit_revision: 2
      })
    );
    expect(result.current.resolveProjectExpectedRevision("project-1")).toBe(2);
    expect(
      result.current.resolveFloorplanExpectedRevision("project-1", "floorplan-1")
    ).toBe(7);

    act(() => {
      result.current.removeProjectDetailCacheEntry("project-1");
    });

    expect(result.current.getProjectDetail("project-1")).toBeNull();
    expect(result.current.hasProjectDetail("project-1")).toBe(false);
    expect(result.current.projectDetailsById["project-1"]).toBeUndefined();
  });
});

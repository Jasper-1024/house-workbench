import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DecisionSceneMapPanel } from "./DecisionSceneMapPanel.jsx";

function buildProject(projectId, longitude, latitude) {
  return {
    display_name: `项目 ${projectId}`,
    latitude_gcj02: latitude,
    longitude_gcj02: longitude,
    project_id: projectId
  };
}

describe("DecisionSceneMapPanel", () => {
  it("auto-fits represented projects again when a small represented set changes", async () => {
    const controller = {
      destroy: vi.fn(),
      fitProjectIds: vi.fn(),
      setProjectGroups: vi.fn()
    };
    const mapControllerFactory = vi.fn(async () => controller);

    const { rerender } = render(
      <DecisionSceneMapPanel
        candidateProjects={[buildProject("project-3", 117.31, 39.21)]}
        mapControllerFactory={mapControllerFactory}
        representedProjects={[
          buildProject("project-2", 117.3, 39.2),
          buildProject("project-1", 117.2, 39.1)
        ]}
        sceneId="scene-1"
      />
    );

    await waitFor(() => {
      expect(controller.fitProjectIds).toHaveBeenCalledWith([
        "project-1",
        "project-2"
      ]);
    });

    rerender(
      <DecisionSceneMapPanel
        candidateProjects={[buildProject("project-4", 117.32, 39.22)]}
        mapControllerFactory={mapControllerFactory}
        representedProjects={[
          buildProject("project-2", 117.3, 39.2),
          buildProject("project-1", 117.2, 39.1),
          buildProject("project-3", 117.31, 39.21)
        ]}
        sceneId="scene-1"
      />
    );

    await waitFor(() => {
      expect(controller.fitProjectIds).toHaveBeenCalledTimes(2);
    });
    expect(controller.fitProjectIds).toHaveBeenLastCalledWith([
      "project-1",
      "project-2",
      "project-3"
    ]);
  });

  it("keeps the viewport stable after the first render for larger represented sets", async () => {
    const controller = {
      destroy: vi.fn(),
      fitProjectIds: vi.fn(),
      setProjectGroups: vi.fn()
    };
    const mapControllerFactory = vi.fn(async () => controller);
    const representedProjects = Array.from({ length: 7 }, (_, index) =>
      buildProject(`project-${index + 1}`, 117.2 + index * 0.01, 39.1 + index * 0.01)
    );

    const { rerender } = render(
      <DecisionSceneMapPanel
        candidateProjects={[]}
        mapControllerFactory={mapControllerFactory}
        representedProjects={representedProjects}
        sceneId="scene-large"
      />
    );

    await waitFor(() => {
      expect(controller.fitProjectIds).toHaveBeenCalledTimes(1);
    });

    rerender(
      <DecisionSceneMapPanel
        candidateProjects={[]}
        mapControllerFactory={mapControllerFactory}
        representedProjects={[
          ...representedProjects,
          buildProject("project-8", 117.28, 39.18)
        ]}
        sceneId="scene-large"
      />
    );

    await waitFor(() => {
      expect(controller.setProjectGroups).toHaveBeenCalledTimes(2);
    });
    expect(controller.fitProjectIds).toHaveBeenCalledTimes(1);
  });
});

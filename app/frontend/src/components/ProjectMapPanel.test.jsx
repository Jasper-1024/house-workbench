import { render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProjectMapPanel } from "./ProjectMapPanel.jsx";

const PROJECTS = [
  {
    project_id: "project-1",
    display_name: "项目一",
    longitude_gcj02: 117.2,
    latitude_gcj02: 39.1
  },
  {
    project_id: "project-2",
    display_name: "项目二",
    longitude_gcj02: 117.3,
    latitude_gcj02: 39.2
  }
];

function createController() {
  return {
    destroy: vi.fn(),
    setProjectBuildingVisibility: vi.fn(),
    setDistrictBoundary: vi.fn(),
    setEditorState: vi.fn(),
    setLabelFields: vi.fn(),
    setPoiSearchState: vi.fn(),
    setProjectBoundaryVisibility: vi.fn(),
    setProjectCreationEnabled: vi.fn(),
    setProjects: vi.fn(),
    setSelectedProject: vi.fn(),
    upsertProject: vi.fn()
  };
}

describe("ProjectMapPanel", () => {
  it("keeps the active map controller instance while visible projects change", async () => {
    const controller = createController();
    const mapControllerFactory = vi.fn(async () => controller);
    const onMapError = vi.fn();
    const onSelectProject = vi.fn();

    const { rerender } = render(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={onMapError}
        onSelectProject={onSelectProject}
        projects={PROJECTS}
        selectedProjectId={null}
      />
    );

    await waitFor(() => {
      expect(mapControllerFactory).toHaveBeenCalledTimes(1);
    });
    await waitFor(() => {
      expect(controller.setProjects).toHaveBeenLastCalledWith(PROJECTS);
    });

    rerender(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={onMapError}
        onSelectProject={onSelectProject}
        projects={[PROJECTS[0]]}
        selectedProjectId={null}
      />
    );

    await waitFor(() => {
      expect(mapControllerFactory).toHaveBeenCalledTimes(1);
      expect(controller.destroy).not.toHaveBeenCalled();
      expect(controller.setProjects).toHaveBeenLastCalledWith([PROJECTS[0]]);
    });
  });

  it("restores a selected project without refocusing the map when requested", async () => {
    const controller = createController();
    const mapControllerFactory = vi.fn(async () => controller);
    const onMapError = vi.fn();
    const onSelectProject = vi.fn();

    const { rerender } = render(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={onMapError}
        onSelectProject={onSelectProject}
        projects={PROJECTS}
        restoreSelectedProjectWithoutFocus
        selectedProjectData={PROJECTS[1]}
        selectedProjectId={null}
      />
    );

    await waitFor(() => {
      expect(mapControllerFactory).toHaveBeenCalledTimes(1);
    });

    controller.setSelectedProject.mockClear();

    rerender(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={onMapError}
        onSelectProject={onSelectProject}
        projects={PROJECTS}
        restoreSelectedProjectWithoutFocus
        selectedProjectData={PROJECTS[1]}
        selectedProjectId="project-2"
      />
    );

    await waitFor(() => {
      expect(controller.setSelectedProject).toHaveBeenCalledWith("project-2", {
        focus: false
      });
    });
  });

  it("applies a restored selected project even when the async controller resolves later", async () => {
    const controller = createController();
    let resolveController;
    const mapControllerFactory = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveController = resolve;
        })
    );

    const { rerender } = render(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={vi.fn()}
        onSelectProject={vi.fn()}
        projects={PROJECTS}
        restoreSelectedProjectWithoutFocus
        selectedProjectData={PROJECTS[1]}
        selectedProjectId={null}
      />
    );

    await waitFor(() => {
      expect(mapControllerFactory).toHaveBeenCalledTimes(1);
    });

    rerender(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={vi.fn()}
        onSelectProject={vi.fn()}
        projects={PROJECTS}
        restoreSelectedProjectWithoutFocus
        selectedProjectData={PROJECTS[1]}
        selectedProjectId="project-2"
      />
    );

    resolveController(controller);

    await waitFor(() => {
      expect(controller.upsertProject).toHaveBeenCalledWith(PROJECTS[1]);
      expect(controller.setSelectedProject).toHaveBeenCalledWith("project-2", {
        focus: false
      });
    });

    expect(controller.setProjects).toHaveBeenCalledWith(PROJECTS);
    expect(controller.setProjects.mock.invocationCallOrder[0]).toBeLessThan(
      controller.upsertProject.mock.invocationCallOrder[0]
    );
  });

  it("reapplies selected project detail after the visible project list refreshes", async () => {
    const controller = createController();
    const mapControllerFactory = vi.fn(async () => controller);

    const { rerender } = render(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={vi.fn()}
        onSelectProject={vi.fn()}
        projects={PROJECTS}
        selectedProjectData={PROJECTS[1]}
        selectedProjectId="project-2"
      />
    );

    await waitFor(() => {
      expect(mapControllerFactory).toHaveBeenCalledTimes(1);
    });

    controller.setProjects.mockClear();
    controller.upsertProject.mockClear();

    rerender(
      <ProjectMapPanel
        initializationEnabled
        mapControllerFactory={mapControllerFactory}
        onMapError={vi.fn()}
        onSelectProject={vi.fn()}
        projects={[PROJECTS[0]]}
        selectedProjectData={PROJECTS[1]}
        selectedProjectId="project-2"
      />
    );

    await waitFor(() => {
      expect(controller.setProjects).toHaveBeenCalledWith([PROJECTS[0]]);
      expect(controller.upsertProject).toHaveBeenCalledWith(PROJECTS[1]);
    });
  });
});

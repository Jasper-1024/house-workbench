import {
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ProjectMapDemoApp } from "./App.jsx";
import { projectListItems } from "./test/workbenchFixtures.js";
import {
  buildWorkbenchAppProps,
  initializeProjectMap,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";

function rerenderWorkbenchWithEnv(workbench, sdkEnv) {
  workbench.rerender(
    <ProjectMapDemoApp
      {...buildWorkbenchAppProps({
        api: workbench.api,
        mapControllerFactory: initializeProjectMap,
        sdkEnv
      })}
    />
  );
}

describe("ProjectMapDemoApp smoke", () => {
  it("renders the desktop workbench and opens a selected project detail", async () => {
    const { loadProjectDetail, loadProjectList } = renderWorkbenchApp();

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    const detailCard = screen.getByLabelText("项目详情");
    expect(
      within(detailCard).getByRole("heading", {
        name: projectListItems[1].display_name
      })
    ).toBeInTheDocument();
  });

  it("renders the mobile shell and switches the bottom sheet into detail mode after selection", async () => {
    renderWorkbenchApp({ viewportWidth: 390 });

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    expect(screen.getByLabelText("手机底部工作台")).toBeInTheDocument();
    expect(
      screen.getByRole("searchbox", { name: "搜索项目或地图" })
    ).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "详情" })).toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "详情" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    expect(
      screen.queryByRole("searchbox", { name: "搜索项目或地图" })
    ).not.toBeInTheDocument();
  });

  it("renders project notes after floorplans and allows direct project-note creation", async () => {
    const createProjectNoteMutation = vi.fn(async () => ({
      project_id: "project-2",
      notes: [
        {
          body: "整体更适合改善自住",
          note_id: "project-2-project-note-2",
          sort_order: 1
        }
      ]
    }));

    renderWorkbenchApp({
      createProjectNoteMutation
    });

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    const detailCard = await screen.findByLabelText("项目详情");
    expect(within(detailCard).getByRole("heading", { name: "户型摘要" })).toBeInTheDocument();
    expect(within(detailCard).getByRole("heading", { name: "楼盘笔记" })).toBeInTheDocument();
    expect(within(detailCard).getByText("河东改善盘，首看楼栋余量和噪音影响。")).toBeInTheDocument();
    expect(within(detailCard).queryByText(/^笔记 1$/)).not.toBeInTheDocument();

    fireEvent.change(within(detailCard).getByLabelText("新增楼盘笔记"), {
      target: { value: "整体更适合改善自住" }
    });
    fireEvent.click(within(detailCard).getByRole("button", { name: "添加楼盘笔记" }));

    await waitFor(() => {
      expect(createProjectNoteMutation).toHaveBeenCalledWith(
        "project-2",
        {
          body: "整体更适合改善自住"
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("does not refetch the project list when sdk env values stay the same across rerenders", async () => {
    const loadProjectList = vi.fn(async () => projectListItems);
    const workbench = renderWorkbenchApp({
      loadProjectList,
      sdkEnv: {
        VITE_AMAP_KEY: "demo-key",
        VITE_AMAP_SECURITY_JS_CODE: "demo-security",
        VITE_API_BASE_URL: "/api"
      }
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
    });

    rerenderWorkbenchWithEnv(workbench, {
      VITE_AMAP_KEY: "demo-key",
      VITE_AMAP_SECURITY_JS_CODE: "demo-security",
      VITE_API_BASE_URL: "/api"
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
    });
  });
});

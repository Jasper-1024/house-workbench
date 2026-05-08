import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  initializeProjectMap,
  mapController,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";
import {
  buildDecisionSceneDetailFixture,
  buildDecisionSceneListFixture
} from "./test/workbenchFixtures.js";

const WORKBENCH_SESSION_KEY = "tj-house.workbenchSessionState.v1";

const { capturedCopilotProps } = vi.hoisted(() => ({
  capturedCopilotProps: { current: null }
}));

vi.mock("./components/CopilotOverlay.jsx", () => ({
  CopilotOverlay: (props) => {
    capturedCopilotProps.current = props;
    return null;
  }
}));

function emitUiAction(value) {
  const handler = capturedCopilotProps.current?.onUiAction;
  if (typeof handler !== "function") {
    throw new Error("CopilotOverlay mock did not capture onUiAction");
  }

  act(() => {
    handler(value);
  });
}

async function emitUiActionAsync(value) {
  const handler = capturedCopilotProps.current?.onUiAction;
  if (typeof handler !== "function") {
    throw new Error("CopilotOverlay mock did not capture onUiAction");
  }

  await act(async () => {
    await handler(value);
  });
}

function seedSceneWorkspaceSession() {
  window.sessionStorage.setItem(
    WORKBENCH_SESSION_KEY,
    JSON.stringify({
      savedAt: Date.now(),
      activeWorkspace: "scene",
      activeSceneId: "decision-scene:demo-1"
    })
  );
}

describe("copilot ui actions", () => {
  it("applies filters_set (patch + replace) and filters_clear", async () => {
    renderWorkbenchApp();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /项目三/ })).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 1,
      actions: [
        {
          type: "filters_set",
          filters: { district: "河东区", saleStatus: "在售" }
        }
      ]
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目三/ })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /项目一/ })).not.toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 2,
      actions: [
        {
          type: "filters_set",
          mode: "replace",
          filters: { saleStatus: "在售" }
        }
      ]
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /项目三/ })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /项目二/ })).not.toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 3,
      actions: [{ type: "filters_clear" }]
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /项目三/ })).toBeInTheDocument();
    });
  });

  it("clears temporary POI mode when filters are applied via Copilot", async () => {
    renderWorkbenchApp();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    const searchInput = screen.getByRole("searchbox", {
      name: "搜索项目或地图"
    });
    fireEvent.change(searchInput, {
      target: {
        value: "天津市儿童医院"
      }
    });
    fireEvent.keyDown(searchInput, {
      key: "Enter"
    });

    await waitFor(() => {
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "天津市儿童医院",
          loading: true,
          requestKey: 1
        })
      );
    });

    await act(async () => {
      initializeProjectMap.lastOnPoiSearchResultsChange({
        activeQuery: "天津市儿童医院",
        error: null,
        loading: false,
        requestKey: 1,
        results: [],
        selectedResultId: null
      });
    });

    await waitFor(() => {
      expect(screen.getByLabelText("地图搜索结果列表")).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 5,
      actions: [
        {
          type: "filters_set",
          filters: { district: "河东区", saleStatus: "在售" }
        }
      ]
    });

    await waitFor(() => {
      expect(screen.queryByLabelText("地图搜索结果列表")).not.toBeInTheDocument();
      expect(screen.getByLabelText("项目结果列表")).toBeInTheDocument();
    });

    expect(screen.getByRole("combobox", { name: "销售状态" })).toHaveValue("在售");
  });

  it("selects a project and focuses the map", async () => {
    const { loadProjectDetail } = renderWorkbenchApp();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 10,
      actions: [{ type: "project_select", project_id: "project-2" }]
    });

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({ env: expect.any(Object) })
      );
    });

    const detailCard = await screen.findByLabelText("项目详情");
    expect(detailCard).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { level: 2, name: /项目二/ })
    ).toBeInTheDocument();
    expect(mapController.setSelectedProject).toHaveBeenCalled();
  });

  it("opens building sales overlay via project_select + building_select", async () => {
    renderWorkbenchApp();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 20,
      actions: [
        { type: "project_select", project_id: "project-2" },
        { type: "building_select", building_id: "project-2:building:1" }
      ]
    });

    await waitFor(() => {
      expect(
        screen.getByRole("dialog", { name: "楼栋销售卡片" })
      ).toBeInTheDocument();
    });
  });

  it("opens floorplan overlay via floorplan_open identity matching", async () => {
    renderWorkbenchApp();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 30,
      actions: [
        { type: "project_select", project_id: "project-2" },
        { type: "floorplan_open", floorplan_id: "project-2:floorplan:89" }
      ]
    });

    await waitFor(() => {
      expect(
        screen.getByRole("dialog", { name: "户型详情卡片" })
      ).toBeInTheDocument();
    });
  });

  it("switches mobile sheet mode via mobile_set_mode and ignores older action_version", async () => {
    renderWorkbenchApp({ viewportWidth: 390 });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 40,
      actions: [{ type: "project_select", project_id: "project-2" }]
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 41,
      actions: [{ type: "mobile_set_mode", mode: "results" }]
    });

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "结果" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    emitUiAction({
      action: "ui_workbench_apply_actions",
      action_version: 40,
      actions: [{ type: "mobile_set_mode", mode: "detail" }]
    });

    expect(screen.getByRole("tab", { name: "结果" })).toHaveAttribute(
      "aria-selected",
      "true"
    );
  });

  it("applies scene_weight_update against the current open scene and syncs the workspace", async () => {
    window.sessionStorage.clear();
    seedSceneWorkspaceSession();

    const nextScene = buildDecisionSceneDetailFixture("decision-scene:demo-1");
    nextScene.dimensions = nextScene.dimensions.map((dimension) =>
      dimension.dimension_key === "commute"
        ? {
            ...dimension,
            weight_percent: 18.5
          }
        : dimension
    );

    const updateWeights = vi.fn(async () => nextScene);
    renderWorkbenchApp({
      api: {
        scene: {
          loadDetail: vi.fn(async () => buildDecisionSceneDetailFixture("decision-scene:demo-1")),
          loadList: vi.fn(async () =>
            buildDecisionSceneListFixture([buildDecisionSceneDetailFixture("decision-scene:demo-1")])
          ),
          updateWeights
        }
      }
    });

    await waitFor(() => {
      expect(screen.getByLabelText("决策场景工作区")).toBeInTheDocument();
      expect(screen.getByRole("spinbutton", { name: "通勤 权重" })).toBeInTheDocument();
    });

    expect(capturedCopilotProps.current?.runForwardedProps?.scene_scope).toEqual(
      expect.objectContaining({
        scene_id: "decision-scene:demo-1",
        candidate_project_ids: expect.arrayContaining(["project-1", "project-2"]),
        candidate_projects: expect.arrayContaining([
          expect.objectContaining({ project_id: "project-2" })
        ]),
        members: expect.arrayContaining([
          expect.objectContaining({
            floorplan_id: expect.any(String),
            scores: expect.arrayContaining([
              expect.objectContaining({
                dimension_key: "commute",
                final_score_source: "rule"
              })
            ])
          })
        ])
      })
    );

    await emitUiActionAsync({
      action: "ui_workbench_apply_actions",
      action_version: 50,
      actions: [
        {
          type: "scene_weight_update",
          weights: [{ dimension_key: "commute", weight_percent: 18.5 }]
        }
      ]
    });

    expect(updateWeights).toHaveBeenCalledWith(
      "decision-scene:demo-1",
      {
        weights: [{ dimension_key: "commute", weight_percent: 18.5 }]
      },
      expect.objectContaining({
        env: expect.any(Object)
      })
    );

    await waitFor(() => {
      expect(screen.getByRole("spinbutton", { name: "通勤 权重" })).toHaveValue(18.5);
    });

    window.sessionStorage.clear();
  });

  it("rejects scene writes without an open scene or explicit scene_id", async () => {
    window.sessionStorage.clear();
    const addMembers = vi.fn();
    renderWorkbenchApp({
      api: {
        scene: {
          addMembers
        }
      }
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
    });

    await emitUiActionAsync({
      action: "ui_workbench_apply_actions",
      action_version: 51,
      actions: [
        {
          type: "scene_member_add",
          floorplan_ids: ["project-2:floorplan:89"]
        }
      ]
    });

    expect(addMembers).not.toHaveBeenCalled();
    await waitFor(() => {
      expect(screen.getByText("未打开决策场景")).toBeInTheDocument();
    });
  });
});

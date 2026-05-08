import {
  act,
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  buildProjectDetailFixture,
  projectListItems
} from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  mapController,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";

const tianjinPoiResults = [
  {
    address: "河西区马场道 225 号",
    cityname: "天津市",
    district: "河西区",
    id: "poi-1",
    latitude_gcj02: 39.1101,
    longitude_gcj02: 117.2191,
    name: "天津市儿童医院",
    type: "综合医院"
  },
  {
    address: "河西区平江道 23 号",
    cityname: "天津市",
    district: "河西区",
    id: "poi-2",
    latitude_gcj02: 39.1033,
    longitude_gcj02: 117.2144,
    name: "天津市儿童医院门诊部",
    type: "医疗"
  }
];

async function waitForWorkbenchReady() {
  await waitFor(() => {
    expect(initializeProjectMap).toHaveBeenCalledTimes(1);
  });
}

async function openProjectDetail(name = /项目二/) {
  fireEvent.click(screen.getByRole("button", { name }));
  await waitFor(() => {
    expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
  });
}

function buildSavedBuildingSalesDetail(projectId, roomUpdates = []) {
  const detail = JSON.parse(JSON.stringify(buildProjectDetailFixture(projectId)));
  const updateMap = new Map(
    roomUpdates.map((item) => [item.building_room_id, item.status_code])
  );

  detail.buildings = (Array.isArray(detail.buildings) ? detail.buildings : []).map((building) => {
    const rooms = (Array.isArray(building.rooms) ? building.rooms : []).map((room) => {
      const nextStatusCode = updateMap.get(room.building_room_id);
      return nextStatusCode
        ? {
            ...room,
            status_code: nextStatusCode
          }
        : room;
    });
    const availableCount = rooms.filter((room) => room.status_code === "available").length;
    const pendingCount = rooms.filter((room) => room.status_code === "pending").length;
    const soldCount = rooms.filter((room) => room.status_code === "sold").length;

    return {
      ...building,
      rooms,
      sale_state:
        availableCount > 0
          ? "available"
          : pendingCount > 0
            ? "mixed"
            : soldCount > 0
              ? "sold_out"
              : "unknown"
    };
  });
  detail.edit_revision = Number(detail.edit_revision || 0) + 1;
  return detail;
}

describe("workbench results", () => {
  it("keeps map-driven selection and detail loading working inside the workbench", async () => {
    const { loadProjectDetail, loadProjectList } = renderWorkbenchApp();

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    await act(async () => {
      initializeProjectMap.lastOnSelectProject(projectListItems[1]);
    });

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        projectListItems[1].project_id,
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
    expect(screen.queryByText("高德官方底图 / 河东真 demo")).not.toBeInTheDocument();
    expect(screen.queryByText("桌面结果视图")).not.toBeInTheDocument();
    expect(screen.queryByText("3 / 3 个项目当前可见")).not.toBeInTheDocument();
    expect(within(detailCard).getByText("誉东苑")).toBeInTheDocument();
    expect(within(detailCard).getByText("海河府")).toBeInTheDocument();
    expect(within(detailCard).getByText(projectListItems[1].address)).toBeInTheDocument();
    expect(
      within(detailCard).getByText("顺驰桥 200m/天津 28min 天津西 32min 天津北 34min")
    ).toBeInTheDocument();
    expect(within(detailCard).queryByText("总价")).not.toBeInTheDocument();
    expect(within(detailCard).getByText("成交率")).toBeInTheDocument();
    expect(within(detailCard).getByText("余 5/16 · 成交 56%")).toBeInTheDocument();
    expect(within(detailCard).getByText("户型摘要")).toBeInTheDocument();
    expect(within(detailCard).getByRole("button", { name: "洋房89平" })).toBeInTheDocument();
    expect(within(detailCard).getByText("余 6/20 · 成交 65%")).toBeInTheDocument();
    expect(within(detailCard).getByText("1#(6)")).toBeInTheDocument();
    expect(within(detailCard).getByRole("button", { name: "洋房128平" })).toBeInTheDocument();
    expect(within(detailCard).getByText("余 2/9 · 成交 67%")).toBeInTheDocument();
    expect(within(detailCard).getByText("2#(20F)")).toBeInTheDocument();
    expect(within(detailCard).queryByText("1#、2#")).not.toBeInTheDocument();
    expect(within(detailCard).queryByText("媒体预览")).not.toBeInTheDocument();
    expect(
      within(screen.getByLabelText("项目结果列表")).getByText("余 5/16 · 成交 56%")
    ).toBeInTheDocument();
    expect(mapController.setSelectedProject).toHaveBeenCalledWith(
      projectListItems[1].project_id
    );
  });

  it("shows aggregated floorplan decision-tag counts in result cards", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    const projectTwoCard = screen.getByRole("button", { name: /项目二/ });
    expect(within(projectTwoCard).getByText("关注 1")).toBeInTheDocument();
    expect(within(projectTwoCard).getByText("重点 1")).toBeInTheDocument();
    expect(within(projectTwoCard).queryByText("冲刺 1")).not.toBeInTheDocument();
  });

  it("switches the left rail into temporary POI search mode without overwriting the selected project", async () => {
    const { loadProjectDetail } = renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail();

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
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
        results: tianjinPoiResults,
        selectedResultId: null
      });
    });

    await waitFor(() => {
      expect(screen.getByLabelText("地图搜索结果列表")).toBeInTheDocument();
    });

    const poiResults = screen.getByLabelText("地图搜索结果列表");
    expect(within(poiResults).getByText("天津市儿童医院")).toBeInTheDocument();
    expect(within(poiResults).getByText("河西区马场道 225 号")).toBeInTheDocument();

    const detailCard = screen.getByLabelText("项目详情");
    expect(
      within(detailCard).getByRole("heading", {
        name: projectListItems[1].display_name
      })
    ).toBeInTheDocument();

    const selectedProjectCallCount = mapController.setSelectedProject.mock.calls.length;

    fireEvent.click(
      within(poiResults)
        .getByText("天津市儿童医院")
        .closest("button")
    );

    await waitFor(() => {
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "天津市儿童医院",
          selectedResultId: "poi-1"
        })
      );
    });

    expect(mapController.setSelectedProject).toHaveBeenCalledTimes(
      selectedProjectCallCount
    );

    fireEvent.change(searchInput, {
      target: {
        value: ""
      }
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目结果列表")).toBeInTheDocument();
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "",
          loading: false
        })
      );
    });
  });

  it("opens a building sales matrix overlay and switches buildings from the map callback path", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail();

    const detailCard = screen.getByLabelText("项目详情");
    expect(within(detailCard).queryByLabelText("楼栋销售")).not.toBeInTheDocument();

    await act(async () => {
      initializeProjectMap.lastOnSelectProjectBuilding?.(
        buildProjectDetailFixture("project-2").buildings[1]
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    const overlay = screen.getByLabelText("楼栋销售卡片");
    const salesTable = within(overlay).getByRole("table", { name: "楼栋销售信息表" });

    expect(
      within(overlay).getByRole("button", { name: "2#" })
    ).toHaveAttribute("aria-pressed", "true");
    expect(salesTable).toBeInTheDocument();
    expect(within(overlay).queryByText("约418万/套")).not.toBeInTheDocument();
    expect(within(overlay).getByText("20F")).toBeInTheDocument();
    expect(within(overlay).getAllByText("1单元")).toHaveLength(2);
    expect(within(overlay).getByText("2002")).toBeInTheDocument();
    expect(within(overlay).getByLabelText("20F 1单元 2002 在售")).toBeInTheDocument();

    fireEvent.click(within(overlay).getByRole("button", { name: "1#" }));

    await waitFor(() => {
      expect(
        within(overlay).getByRole("button", { name: "1#" })
      ).toHaveAttribute("aria-pressed", "true");
    });
    expect(within(overlay).queryByText("约270万/套")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("约310万/套")).not.toBeInTheDocument();
    expect(within(overlay).getAllByText("2单元")).toHaveLength(2);
    expect(within(overlay).getAllByText("1601").length).toBeGreaterThan(0);
    expect(within(overlay).getByLabelText("16F 1单元 1601 锁定")).toBeInTheDocument();
    expect(within(overlay).getByText("105㎡")).toBeInTheDocument();
    expect(within(overlay).getAllByText("在售").length).toBeGreaterThan(0);
    expect(within(overlay).getAllByText("锁定").length).toBeGreaterThan(0);
    expect(within(overlay).getAllByText("已售").length).toBeGreaterThan(0);
  });

  it("opens the matching floorplan when clicking a room cell and falls back to area matching", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail();

    await act(async () => {
      initializeProjectMap.lastOnSelectProjectBuilding?.(
        buildProjectDetailFixture("project-2").buildings[0]
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    const overlay = screen.getByLabelText("楼栋销售卡片");
    fireEvent.click(within(overlay).getByLabelText("16F 2单元 1602 已售"));

    await waitFor(() => {
      expect(screen.queryByLabelText("楼栋销售卡片")).not.toBeInTheDocument();
    });

    const floorplanOverlay = screen.getByLabelText("户型详情卡片");
    expect(
      within(floorplanOverlay).getByRole("heading", { name: "洋房102平" })
    ).toBeInTheDocument();
    expect(
      within(floorplanOverlay).getByText("项目二 · 3室2厅2卫 · 建面 102㎡")
    ).toBeInTheDocument();
    expect(
      within(floorplanOverlay).getByRole("button", { name: "返回楼栋销售" })
    ).toBeInTheDocument();

    fireEvent.click(
      within(floorplanOverlay).getByRole("button", { name: "返回楼栋销售" })
    );

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });
    expect(
      within(screen.getByLabelText("楼栋销售卡片")).getByRole("button", {
        name: "1#"
      })
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("toggles room statuses in building-sales edit mode and discards drafts on exit", async () => {
    const { saveProjectBuildingSalesEditSessionMutation } = renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail();

    await act(async () => {
      initializeProjectMap.lastOnSelectProjectBuilding?.(
        buildProjectDetailFixture("project-2").buildings[0]
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    const overlay = screen.getByLabelText("楼栋销售卡片");
    fireEvent.click(within(overlay).getByRole("button", { name: "编辑" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });

    fireEvent.click(within(overlay).getByLabelText("18F 1单元 1802 在售"));

    await waitFor(() => {
      expect(within(overlay).getByLabelText("18F 1单元 1802 已售")).toBeInTheDocument();
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "退出编辑" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "编辑" })).toBeInTheDocument();
    });
    expect(within(overlay).getByLabelText("18F 1单元 1802 在售")).toBeInTheDocument();
    expect(saveProjectBuildingSalesEditSessionMutation).not.toHaveBeenCalled();

    fireEvent.click(within(overlay).getByLabelText("18F 1单元 1802 在售"));

    await waitFor(() => {
      expect(screen.getByLabelText("户型详情卡片")).toBeInTheDocument();
    });
  });

  it("saves building-sales room-status edits and refreshes the overlay detail", async () => {
    const saveProjectBuildingSalesEditSessionMutation = vi.fn(async (projectId, payload) =>
      buildSavedBuildingSalesDetail(projectId, payload?.room_updates || [])
    );
    renderWorkbenchApp({
      saveProjectBuildingSalesEditSessionMutation
    });

    await waitForWorkbenchReady();
    await openProjectDetail();

    await act(async () => {
      initializeProjectMap.lastOnSelectProjectBuilding?.(
        buildProjectDetailFixture("project-2").buildings[0]
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    const overlay = screen.getByLabelText("楼栋销售卡片");
    fireEvent.click(within(overlay).getByRole("button", { name: "编辑" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });

    fireEvent.click(within(overlay).getByLabelText("18F 1单元 1802 在售"));
    fireEvent.click(within(overlay).getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(saveProjectBuildingSalesEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        {
          room_updates: [
            {
              building_room_id: "project-2:building:1:18:1:1802",
              status_code: "sold"
            }
          ]
        },
        expect.objectContaining({
          env: expect.any(Object),
          expectedRevision: 0,
          leaseToken: expect.any(String)
        })
      );
    });

    await waitFor(() => {
      expect(within(overlay).getByLabelText("18F 1单元 1802 已售")).toBeInTheDocument();
    });
    expect(within(overlay).getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
  });

  it("clears stale POI results as soon as the draft query diverges from the submitted query", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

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
        results: [tianjinPoiResults[0]],
        selectedResultId: null
      });
    });

    await waitFor(() => {
      expect(screen.getByLabelText("地图搜索结果列表")).toBeInTheDocument();
    });

    fireEvent.change(searchInput, {
      target: {
        value: "天津市肿瘤医院"
      }
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目结果列表")).toBeInTheDocument();
      expect(screen.queryByLabelText("地图搜索结果列表")).not.toBeInTheDocument();
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "",
          loading: false,
          results: []
        })
      );
    });
  });

  it("returns mobile detail browsing to results mode before submitting a new query", async () => {
    const { loadProjectDetail } = renderWorkbenchApp({
      viewportWidth: 390
    });

    await waitForWorkbenchReady();
    await openProjectDetail();

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByRole("tab", { name: "详情" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    expect(
      screen.queryByRole("searchbox", { name: "搜索项目或地图" })
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("tab", { name: "结果" }));

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "结果" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        screen.getByRole("searchbox", { name: "搜索项目或地图" })
      ).toBeInTheDocument();
    });

    const searchInput = screen.getByRole("searchbox", {
      name: "搜索项目或地图"
    });
    fireEvent.change(searchInput, {
      target: {
        value: "天津市儿童医院"
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "搜索" }));

    await waitFor(() => {
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "天津市儿童医院",
          loading: true,
          requestKey: 1
        })
      );
      expect(screen.getByRole("tab", { name: "结果" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
    });
  });

  it("supports selecting a project from the results list and syncs the map selection", async () => {
    const { loadProjectDetail } = renderWorkbenchApp();

    await waitForWorkbenchReady();

    const resultsList = screen.getByLabelText("项目结果列表");
    expect(within(resultsList).getByText("2028.12")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    expect(mapController.setSelectedProject).toHaveBeenCalledWith("project-2");
    const detailCard = screen.getByLabelText("项目详情");
    expect(
      within(detailCard).getByRole("heading", {
        name: projectListItems[1].display_name
      })
    ).toBeInTheDocument();
    expect(screen.getByText("地图显示")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "区域边界" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "成交率" })).toBeInTheDocument();
    expect(screen.queryByLabelText("地图显示摘要")).not.toBeInTheDocument();
  });

  it("lets the desktop results panel collapse into a narrow handle and expand again", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    const resultsList = screen.getByLabelText("项目结果列表");
    fireEvent.click(
      within(resultsList).getByRole("button", { name: "收起结果列表" })
    );

    await waitFor(() => {
      expect(resultsList.className).toContain("results-panel--collapsed");
      expect(
        within(resultsList).getByRole("button", { name: "展开结果列表" })
      ).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /项目一/ })).not.toBeInTheDocument();
    });

    fireEvent.click(
      within(resultsList).getByRole("button", { name: "展开结果列表" })
    );

    await waitFor(() => {
      expect(resultsList.className).not.toContain("results-panel--collapsed");
      expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
    });
  });

  it("lets the user close the detail panel and clears the selected project", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail();

    fireEvent.click(screen.getByRole("button", { name: "关闭项目详情" }));

    await waitFor(() => {
      expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
      expect(mapController.setSelectedProject).toHaveBeenLastCalledWith(null);
    });
  });

  it("updates the map label field selection from the compact control bar", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: "成交率" }));

    await waitFor(() => {
      expect(mapController.setLabelFields).toHaveBeenCalled();
    });
  });

  it("applies filters, shows active chips, and lets chips clear conditions", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.change(screen.getByLabelText("区域"), {
      target: { value: "河东区" }
    });

    expect(screen.getByText("2 / 3 个项目")).toBeInTheDocument();
    expect(screen.queryByLabelText("地图显示摘要")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /项目一/ })).not.toBeInTheDocument();
    await waitFor(() => {
      expect(mapController.setDistrictBoundary).toHaveBeenCalledWith("河东区");
    });

    fireEvent.click(screen.getByRole("button", { name: "清空" }));

    expect(screen.getByText("3 / 3 个项目")).toBeInTheDocument();
    expect(screen.queryByLabelText("地图显示摘要")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /项目一/ })).toBeInTheDocument();
    await waitFor(() => {
      expect(mapController.setDistrictBoundary).toHaveBeenCalledWith(null);
    });
  });

  it("lets the user disable and re-enable district boundary display from the map display bar", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.change(screen.getByLabelText("区域"), {
      target: { value: "河东区" }
    });

    await waitFor(() => {
      expect(mapController.setDistrictBoundary).toHaveBeenLastCalledWith("河东区");
    });

    fireEvent.click(screen.getByRole("button", { name: "区域边界" }));

    await waitFor(() => {
      expect(mapController.setDistrictBoundary).toHaveBeenLastCalledWith(null);
    });

    fireEvent.click(screen.getByRole("button", { name: "区域边界" }));

    await waitFor(() => {
      expect(mapController.setDistrictBoundary).toHaveBeenLastCalledWith("河东区");
    });
  });

  it("lets the user disable and re-enable project boundary display from the map display bar", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: "小区范围" }));

    await waitFor(() => {
      expect(mapController.setProjectBoundaryVisibility).toHaveBeenLastCalledWith(
        false
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "小区范围" }));

    await waitFor(() => {
      expect(mapController.setProjectBoundaryVisibility).toHaveBeenLastCalledWith(
        true
      );
    });
  });

  it("lets the user disable and re-enable selected project building display from the map display bar", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: "楼栋信息" }));

    await waitFor(() => {
      expect(mapController.setProjectBuildingVisibility).toHaveBeenLastCalledWith(
        false
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "楼栋信息" }));

    await waitFor(() => {
      expect(mapController.setProjectBuildingVisibility).toHaveBeenLastCalledWith(
        true
      );
    });
  });

  it("shows an empty state and clears selection when filters remove the selected project", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();
    await openProjectDetail(/项目一/);

    fireEvent.change(screen.getByLabelText("单价下限"), {
      target: { value: "50000" }
    });

    expect(screen.getAllByText("当前筛选结果为空").length).toBeGreaterThan(0);
    expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
  });

  it("revalidates cached project detail when reopening so newer backend changes become visible", async () => {
    let detailRequestCount = 0;
    const loadProjectDetail = vi.fn(async (projectId) => {
      detailRequestCount += 1;

      return buildProjectDetailFixture(projectId, {
        metro_commute_targets:
          detailRequestCount === 1
            ? [
                { target_code: "tj", target_label: "天津", commute_minutes: 25 },
                { target_code: "tjx", target_label: "天津西", commute_minutes: 29 },
                { target_code: "tjb", target_label: "天津北", commute_minutes: 31 }
              ]
            : [
                { target_code: "tj", target_label: "天津", commute_minutes: 27 },
                { target_code: "tjx", target_label: "天津西", commute_minutes: 22 },
                { target_code: "tjb", target_label: "天津北", commute_minutes: 30 }
              ],
        metro_commute_tianjin_minutes: detailRequestCount === 1 ? 25 : 27,
        metro_commute_tianjinxi_minutes: detailRequestCount === 1 ? 29 : 22,
        metro_commute_tianjinbei_minutes: detailRequestCount === 1 ? 31 : 30,
        metro_commute_hub_code: detailRequestCount === 1 ? "tj" : "tjx",
        metro_commute_minutes: detailRequestCount === 1 ? 25 : 22,
        metro_commute_summary_text:
          detailRequestCount === 1
            ? "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min"
            : "顺驰桥 200m/天津 30min 天津西 25min 天津北 33min"
      });
    });

    renderWorkbenchApp({ loadProjectDetail });

    await waitForWorkbenchReady();
    await openProjectDetail();

    expect(loadProjectDetail).toHaveBeenCalledTimes(1);
    expect(
      within(screen.getByLabelText("项目详情")).getByText(
        "顺驰桥 200m/天津 28min 天津西 32min 天津北 34min"
      )
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "关闭项目详情" }));

    await waitFor(() => {
      expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
    });

    await openProjectDetail();

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledTimes(2);
    });

    await waitFor(() => {
      expect(
        within(screen.getByLabelText("项目详情")).getByText(
          "顺驰桥 200m/天津 30min 天津西 25min 天津北 33min"
        )
      ).toBeInTheDocument();
    });
  });

  it("shows a clear API error when the project list cannot be loaded", async () => {
    const loadProjectList = vi.fn(async () => {
      throw new Error("读取项目列表失败。");
    });

    renderWorkbenchApp({ loadProjectList });

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("项目数据读取失败");
    });
    expect(initializeProjectMap).not.toHaveBeenCalled();
  });

  it("blocks map initialization when GaoDe official credentials are missing", async () => {
    const loadProjectList = vi.fn(async () => projectListItems);

    renderWorkbenchApp({
      loadProjectList,
      sdkEnv: { VITE_API_BASE_URL: "http://127.0.0.1:8010" }
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole("alert")).toHaveTextContent("缺少高德官方配置");
    expect(initializeProjectMap).not.toHaveBeenCalled();
  });
});

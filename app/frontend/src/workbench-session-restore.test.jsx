import {
  act,
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  buildLeaseFixture,
  buildProjectDetailFixture
} from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  mapController,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";
import {
  readWorkbenchSessionState,
  updateWorkbenchSessionState
} from "./lib/workbenchSessionState.js";
import { writeEditLeaseSession } from "./lib/editLeaseSession.js";

const projectTwoDetailFixture = buildProjectDetailFixture("project-2");
const primaryProjectTwoFloorplan = projectTwoDetailFixture.media.floorplans[0];
const PRIMARY_FLOORPLAN_ID = primaryProjectTwoFloorplan.floorplan_id;
const PRIMARY_FLOORPLAN_TITLE = primaryProjectTwoFloorplan.layout_name;
const PRIMARY_FLOORPLAN_REVIEW_IMAGE_ID = primaryProjectTwoFloorplan.image_items[0]?.image_id;
const PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC =
  primaryProjectTwoFloorplan.image_items[0]?.local_media_url ||
  primaryProjectTwoFloorplan.image_items[0]?.media_url;
const PRIMARY_FLOORPLAN_SPOT_ID = primaryProjectTwoFloorplan.spots[1]?.spot_id;
const PRIMARY_FLOORPLAN_LEAD_PHOTO_ID = primaryProjectTwoFloorplan.photos[1]?.photo_id;
const PRIMARY_RETURN_BUILDING_ID = "project-2:building:1";

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const primaryFloorplanReviewAltPattern = new RegExp(
  `${escapeRegExp(projectTwoDetailFixture.display_name)} ${escapeRegExp(PRIMARY_FLOORPLAN_TITLE)} 评测图`
);

function primeFloorplanViewport(overlay, imagePattern = primaryFloorplanReviewAltPattern) {
  const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
  const targetImage = within(overlay).getByAltText(imagePattern);

  Object.defineProperties(overlayViewport, {
    clientHeight: {
      configurable: true,
      value: 340
    },
    clientWidth: {
      configurable: true,
      value: 320
    }
  });
  overlayViewport.getBoundingClientRect = () => ({
    bottom: 340,
    height: 340,
    left: 0,
    right: 320,
    top: 0,
    width: 320,
    x: 0,
    y: 0
  });
  Object.defineProperties(targetImage, {
    naturalHeight: {
      configurable: true,
      value: 1200
    },
    naturalWidth: {
      configurable: true,
      value: 1600
    }
  });

  fireEvent.load(targetImage);
  fireEvent(window, new Event("resize"));

  return {
    overlayViewport,
    targetImage
  };
}

describe("workbench session restore", () => {
  it("restores the mobile floorplan detail after a workbench-session reload snapshot", async () => {
    updateWorkbenchSessionState({
      floorplan: {
        overlayEditing: false,
        projectId: "project-2",
        selectedFloorplanId: PRIMARY_FLOORPLAN_ID,
        selectedFloorplanLookupKey: PRIMARY_FLOORPLAN_ID,
        summaryEditing: false
      },
      projectEditMode: false,
      selectedProjectId: "project-2"
    });

    const { loadProjectDetail, loadProjectList, unmount } = renderWorkbenchApp({
      viewportWidth: 390
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    const floorplanOverlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    expect(within(floorplanOverlay).getByText("户型详情")).toBeInTheDocument();
    expect(
      within(floorplanOverlay).getByRole("heading", { name: PRIMARY_FLOORPLAN_TITLE })
    ).toBeInTheDocument();
    await act(async () => {
      unmount();
    });
  });

  it("restores the mobile floorplan browsing state after refresh", async () => {
    updateWorkbenchSessionState({
      floorplan: {
        activeImageIndex: 0,
        mobilePanelTab: "spot",
        mobileSheetHeight: 108,
        overlayEditing: false,
        projectId: "project-2",
        returnBuildingId: PRIMARY_RETURN_BUILDING_ID,
        selectedFloorplanId: PRIMARY_FLOORPLAN_ID,
        selectedFloorplanLookupKey: PRIMARY_FLOORPLAN_ID,
        selectedImageId: PRIMARY_FLOORPLAN_REVIEW_IMAGE_ID,
        selectedImageSrc: PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC,
        selectedLeadPhotoId: PRIMARY_FLOORPLAN_LEAD_PHOTO_ID,
        selectedSpotId: PRIMARY_FLOORPLAN_SPOT_ID,
        showUnlinkedContent: false,
        summaryEditing: false,
        viewerImageId: PRIMARY_FLOORPLAN_REVIEW_IMAGE_ID,
        viewerImageSrc: PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC,
        viewerTransform: {
          scale: 1.35,
          x: 24,
          y: -18
        }
      },
      mobileSheetMode: "detail",
      projectEditMode: false,
      selectedProjectId: "project-2"
    });

    const { loadProjectDetail } = renderWorkbenchApp({
      viewportHeight: 1000,
      viewportWidth: 390
    });

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    primeFloorplanViewport(overlay);

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "评测图" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-pressed", "true");
    });

    const sheet = screen.getByLabelText("户型详情底部工作台");
    expect(sheet.className).toContain("mobile-sheet--collapsed");
    expect(within(overlay).getByRole("button", { name: "返回楼栋销售" })).toBeInTheDocument();

    await waitFor(() => {
      expect(overlay.querySelector(".floorplan-overlay__image-stage")?.style.transform).toContain(
        "translate3d(24px, -18px, 0) scale(1.35)"
      );
    });
  });

  it("waits for the full project detail payload before deciding whether floorplan restore is possible", async () => {
    updateWorkbenchSessionState({
      floorplan: {
        overlayEditing: false,
        projectId: "project-2",
        selectedFloorplanId: PRIMARY_FLOORPLAN_ID,
        selectedFloorplanLookupKey: PRIMARY_FLOORPLAN_ID,
        summaryEditing: false
      },
      mobileSheetMode: "detail",
      projectEditMode: false,
      selectedProjectId: "project-2"
    });

    let resolveDetail;
    const loadProjectDetail = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveDetail = resolve;
        })
    );

    renderWorkbenchApp({
      loadProjectDetail,
      viewportWidth: 390
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    expect(screen.queryByRole("dialog", { name: "户型详情卡片" })).not.toBeInTheDocument();
    expect(readWorkbenchSessionState()?.floorplan).toEqual(
      expect.objectContaining({
        projectId: "project-2",
        selectedFloorplanId: PRIMARY_FLOORPLAN_ID
      })
    );

    await act(async () => {
      resolveDetail(buildProjectDetailFixture("project-2"));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });
  });

  it("restores project and floorplan edit modes after refresh without reviving unsaved drafts", async () => {
    updateWorkbenchSessionState({
      floorplan: {
        overlayEditing: true,
        projectId: "project-2",
        selectedFloorplanId: PRIMARY_FLOORPLAN_ID,
        selectedFloorplanLookupKey: PRIMARY_FLOORPLAN_ID,
        summaryEditing: false
      },
      projectEditMode: true,
      selectedProjectId: "project-2"
    });
    writeEditLeaseSession({
      clientId: "lease-client-1",
      leaseToken: "lease-123",
      renewIntervalSeconds: 30
    });

    const renewEditLeaseMutation = vi.fn(async () => buildLeaseFixture());
    const { loadProjectDetail, loadProjectEditContext, loadProjectList, unmount } =
      renderWorkbenchApp({
        renewEditLeaseMutation,
        viewportWidth: 390
      });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(loadProjectEditContext).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(renewEditLeaseMutation).toHaveBeenCalled();
    });

    await waitFor(() => {
      expect(screen.getByLabelText("编辑项目名称")).toHaveValue("项目二");
    });

    const detailCard = screen.getByLabelText("项目详情");
    expect(within(detailCard).getByTestId("project-edit-toggle")).toHaveTextContent(
      "退出编辑"
    );

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    const floorplanOverlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    expect(
      within(floorplanOverlay).getByTestId("floorplan-overlay-edit-toggle")
    ).toHaveTextContent("退出编辑");
    await waitFor(() => {
      expect(within(floorplanOverlay).getByLabelText("编辑详情入户面积")).toHaveValue(
        "81.9㎡"
      );
      expect(within(floorplanOverlay).getByLabelText("编辑详情总面积")).toHaveValue(
        "96.8㎡"
      );
    });
    expect(within(floorplanOverlay).queryByLabelText("编辑详情单价")).not.toBeInTheDocument();
    await act(async () => {
      unmount();
    });
  });

  it("restores the mobile result tab instead of forcing detail after refresh", async () => {
    updateWorkbenchSessionState({
      filters: {
        district: "all",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "",
        saleStatus: "all"
      },
      mobileSheetMode: "results",
      projectEditMode: false,
      selectedProjectId: "project-2"
    });

    const { loadProjectList } = renderWorkbenchApp({
      viewportWidth: 390
    });

    await waitFor(() => {
      expect(screen.getByLabelText("手机底部工作台")).toBeInTheDocument();
    });

    const tablist = screen.getByRole("tablist", { name: "手机工作台模式" });
    expect(within(tablist).getByRole("tab", { name: "结果" })).toHaveAttribute(
      "aria-selected",
      "true"
    );
    expect(within(tablist).getByRole("tab", { name: "详情" })).toHaveAttribute(
      "aria-selected",
      "false"
    );
    expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    });
  });

  it("persists and restores the saved map viewport after refresh without requiring a selected project", async () => {
    const expectedViewport = {
      centerLat: 39.1266,
      centerLng: 117.2455,
      zoom: 13.5
    };

    const firstRender = renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    await act(async () => {
      initializeProjectMap.lastOnViewportChange(expectedViewport);
    });

    await waitFor(() => {
      expect(readWorkbenchSessionState()?.mapViewport).toEqual(expectedViewport);
    });

    firstRender.unmount();

    renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    expect(initializeProjectMap).toHaveBeenCalledWith(
      expect.objectContaining({
        initialViewport: expectedViewport
      })
    );
    expect(mapController.setSelectedProject).toHaveBeenCalledWith(null);
  });

  it("restores the saved map viewport without letting selected-project restore refocus the map", async () => {
    const expectedViewport = {
      centerLat: 39.1555,
      centerLng: 117.2888,
      zoom: 14
    };

    updateWorkbenchSessionState({
      filters: {
        district: "all",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "",
        saleStatus: "all"
      },
      mapViewport: expectedViewport,
      projectEditMode: false,
      selectedProjectId: "project-2"
    });

    const { loadProjectDetail } = renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    expect(initializeProjectMap).toHaveBeenCalledWith(
      expect.objectContaining({
        initialViewport: expectedViewport
      })
    );

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
    });
  });

  it("restores the filtered result list after refresh from workbench session state", async () => {
    updateWorkbenchSessionState({
      filters: {
        district: "all",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "河东区",
        saleStatus: "all"
      },
      projectEditMode: false,
      selectedProjectId: null
    });

    renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    expect(screen.getByLabelText("搜索项目或地图")).toHaveValue("河东区");
    expect(screen.getByText("2 / 3 个项目")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /项目一/ })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /项目三/ })).toBeInTheDocument();
  });

  it("restores building marker visibility after refresh", async () => {
    updateWorkbenchSessionState({
      projectEditMode: false,
      selectedProjectId: null,
      showProjectBuildings: false
    });

    renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    expect(initializeProjectMap).toHaveBeenCalledWith(
      expect.objectContaining({
        showProjectBuildings: false
      })
    );
    expect(mapController.setProjectBuildingVisibility).toHaveBeenCalledWith(false);
  });

  it("restores selected-project building markers after refresh once detail payload loads", async () => {
    updateWorkbenchSessionState({
      projectEditMode: false,
      selectedProjectId: "project-2",
      showProjectBuildings: true
    });

    const { loadProjectDetail, loadProjectList } = renderWorkbenchApp();

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(mapController.upsertProject).toHaveBeenCalledWith(
        expect.objectContaining({
          project_id: "project-2",
          buildings: expect.arrayContaining([
            expect.objectContaining({
              building_id: expect.any(String)
            })
          ])
        })
      );
    });

    expect(mapController.setProjectBuildingVisibility).toHaveBeenCalledWith(true);
  });

  it("restores the selected building sales overlay after refresh", async () => {
    updateWorkbenchSessionState({
      projectEditMode: false,
      selectedBuildingId: "project-2:building:1",
      selectedProjectId: "project-2"
    });

    const { loadProjectDetail } = renderWorkbenchApp();

    await waitFor(() => {
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    expect(
      within(screen.getByLabelText("楼栋销售卡片")).getByRole("button", {
        name: "1#"
      })
    ).toBeInTheDocument();
  });

  it("restores temporary POI search mode after refresh and replays the query", async () => {
    updateWorkbenchSessionState({
      filters: {
        district: "all",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "天津市儿童医院",
        saleStatus: "all"
      },
      poiSearch: {
        activeQuery: "天津市儿童医院",
        selectedResultId: "poi-1"
      },
      projectEditMode: false,
      selectedProjectId: null
    });

    renderWorkbenchApp();

    await waitFor(() => {
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
      expect(mapController.setPoiSearchState).toHaveBeenLastCalledWith(
        expect.objectContaining({
          activeQuery: "天津市儿童医院",
          loading: true,
          requestKey: 1,
          selectedResultId: "poi-1"
        })
      );
    });

    expect(screen.getByLabelText("搜索项目或地图")).toHaveValue("天津市儿童医院");

    await act(async () => {
      initializeProjectMap.lastOnPoiSearchResultsChange({
        activeQuery: "天津市儿童医院",
        error: null,
        loading: false,
        requestKey: 1,
        results: [
          {
            address: "河西区马场道 225 号",
            cityname: "天津市",
            district: "河西区",
            id: "poi-1",
            latitude_gcj02: 39.1101,
            longitude_gcj02: 117.2191,
            name: "天津市儿童医院",
            type: "综合医院"
          }
        ],
        selectedResultId: "poi-1"
      });
    });

    await waitFor(() => {
      expect(screen.getByLabelText("地图搜索结果列表")).toBeInTheDocument();
      expect(screen.queryByLabelText("项目结果列表")).not.toBeInTheDocument();
    });
  });
});

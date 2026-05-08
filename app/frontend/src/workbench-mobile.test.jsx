import {
  act,
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { readWorkbenchSessionState } from "./lib/workbenchSessionState.js";
import { buildProjectDetailFixture } from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  mapController,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";

const projectTwoDetailFixture = buildProjectDetailFixture("project-2");
const projectTwoDisplayName = projectTwoDetailFixture.display_name;
const primaryProjectTwoFloorplan = projectTwoDetailFixture.media.floorplans[0];
const PRIMARY_FLOORPLAN_ID = primaryProjectTwoFloorplan.floorplan_id;
const PRIMARY_FLOORPLAN_TITLE = primaryProjectTwoFloorplan.layout_name;
const UPDATED_PRIMARY_FLOORPLAN_TITLE = "洋房100平";
const PRIMARY_FLOORPLAN_NOTE_ID = primaryProjectTwoFloorplan.notes[0]?.note_id;
const PRIMARY_FLOORPLAN_SPOT_ID = primaryProjectTwoFloorplan.spots[0]?.spot_id;
const SECONDARY_FLOORPLAN_SPOT_ID = primaryProjectTwoFloorplan.spots[1]?.spot_id;
const UNLINKED_FLOORPLAN_NOTE_ID = primaryProjectTwoFloorplan.notes[1]?.note_id;
const PRIMARY_FLOORPLAN_PHOTO_ID = primaryProjectTwoFloorplan.photos[0]?.photo_id;
const PRIMARY_FLOORPLAN_PHOTO_TITLE =
  primaryProjectTwoFloorplan.photos[0]?.title || "样板间";
const SECONDARY_FLOORPLAN_PHOTO_ID = primaryProjectTwoFloorplan.photos[1]?.photo_id;
const UNLINKED_FLOORPLAN_PHOTO_ID = primaryProjectTwoFloorplan.photos[2]?.photo_id;

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const primaryFloorplanLayoutAltPattern = new RegExp(
  `${escapeRegExp(projectTwoDisplayName)} ${escapeRegExp(PRIMARY_FLOORPLAN_TITLE)} 户型图`
);

async function waitForWorkbenchReady() {
  await waitFor(() => {
    expect(initializeProjectMap).toHaveBeenCalledTimes(1);
  });
}

async function openMobileProjectDetail(options = {}) {
  const renderResult = renderWorkbenchApp({
    viewportWidth: 390,
    ...options
  });

  await waitForWorkbenchReady();

  fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

  await waitFor(() => {
    expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
  });

  return renderResult;
}

async function openMobileFloorplanOverlay(options = {}, buttonName = PRIMARY_FLOORPLAN_TITLE) {
  await openMobileProjectDetail(options);

  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: buttonName }));
  });

  await waitFor(() => {
    expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
  });

  return screen.getByRole("dialog", { name: "户型详情卡片" });
}

function primeMobileFloorplanViewport(overlay) {
  const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
  const layoutImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);

  Object.defineProperties(overlayViewport, {
    clientWidth: {
      configurable: true,
      value: 320
    },
    clientHeight: {
      configurable: true,
      value: 340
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
  Object.defineProperties(layoutImage, {
    naturalWidth: {
      configurable: true,
      value: 1600
    },
    naturalHeight: {
      configurable: true,
      value: 1200
    }
  });

  fireEvent.load(layoutImage);
  fireEvent(window, new Event("resize"));

  return {
    layoutImage,
    overlayViewport
  };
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

describe("workbench mobile", () => {
  it("renders a mobile map-plus-sheet shell and switches to detail mode after selection", async () => {
    renderWorkbenchApp({ viewportWidth: 390 });

    await waitForWorkbenchReady();

    expect(screen.queryByLabelText("桌面工作台摘要")).not.toBeInTheDocument();
    expect(screen.getByLabelText("手机底部工作台")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "详情" })).toBeDisabled();
    expect(screen.queryByText("高德官方底图 / 手机主版")).not.toBeInTheDocument();
    expect(screen.queryByText("手机结果视图")).not.toBeInTheDocument();
    expect(screen.queryByText("3 / 3 个项目当前可见")).not.toBeInTheDocument();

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

    fireEvent.click(screen.getByRole("button", { name: "关闭项目详情" }));

    await waitFor(() => {
      expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "结果" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(mapController.setSelectedProject).toHaveBeenLastCalledWith(null);
    });
  });

  it("lets the mobile bottom sheet drag between snap heights", async () => {
    renderWorkbenchApp({ viewportWidth: 390, viewportHeight: 1000 });

    await waitForWorkbenchReady();

    const sheet = screen.getByLabelText("手机底部工作台");
    const dragZone = screen.getByLabelText("拖动手机底部工作台");
    const initialHeight = Number.parseFloat(sheet.style.height);

    fireEvent.pointerDown(dragZone, {
      pointerId: 11,
      clientY: 700
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 11,
      clientY: 200
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 11,
      clientY: 200
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(1000);
      expect(sheet.className).toContain("mobile-sheet--expanded");
    });

    fireEvent.pointerDown(dragZone, {
      pointerId: 12,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 12,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 12,
      clientY: 1320
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBeLessThan(initialHeight);
      expect(Number.parseFloat(sheet.style.height)).toBe(108);
      expect(sheet.className).toContain("mobile-sheet--collapsed");
    });
  });

  it("grows the collapsed mobile sheet when the compact footer needs more height", async () => {
    renderWorkbenchApp({ viewportWidth: 390, viewportHeight: 1000 });

    await waitForWorkbenchReady();

    const measureSheet = document.querySelector(".mobile-sheet--measure");
    expect(measureSheet).not.toBeNull();
    measureSheet.getBoundingClientRect = () => ({
      width: 390,
      height: 148,
      top: 0,
      right: 390,
      bottom: 148,
      left: 0,
      x: 0,
      y: 0,
      toJSON: () => ({})
    });

    fireEvent(window, new Event("resize"));

    const sheet = screen.getByLabelText("手机底部工作台");
    const dragZone = screen.getByLabelText("拖动手机底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 13,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 13,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 13,
      clientY: 1320
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(148);
      expect(sheet.className).toContain("mobile-sheet--collapsed");
      expect(screen.getByRole("tab", { name: "结果" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "详情" })).toBeInTheDocument();
    });
  });

  it("lets the collapsed footer drag upward to expand the mobile sheet", async () => {
    renderWorkbenchApp({ viewportWidth: 390, viewportHeight: 1000 });

    await waitForWorkbenchReady();

    const sheet = screen.getByLabelText("手机底部工作台");
    const dragZone = screen.getByLabelText("拖动手机底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 41,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 41,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 41,
      clientY: 1320
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(108);
      expect(sheet.className).toContain("mobile-sheet--collapsed");
    });

    const footer = screen.getByLabelText("手机工作台底部栏");

    fireEvent.pointerDown(footer, {
      pointerId: 42,
      clientY: 700
    });
    fireEvent.pointerMove(footer, {
      pointerId: 42,
      clientY: 300
    });
    fireEvent.pointerUp(footer, {
      pointerId: 42,
      clientY: 300
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(382);
      expect(sheet.className).toContain("mobile-sheet--medium");
    });
  });

  it("returns the expanded mobile sheet to the map split when wheeling upward at the top", async () => {
    await openMobileProjectDetail({ viewportHeight: 1000 });

    const sheet = screen.getByLabelText("手机底部工作台");
    const dragZone = screen.getByLabelText("拖动手机底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 21,
      clientY: 700
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 21,
      clientY: 160
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 21,
      clientY: 160
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(1000);
      expect(sheet.className).toContain("mobile-sheet--expanded");
    });

    const mobileSheetBody = document.querySelector(".mobile-sheet__body");
    expect(mobileSheetBody).not.toBeNull();

    Object.defineProperty(mobileSheetBody, "scrollTop", {
      configurable: true,
      writable: true,
      value: 0
    });

    fireEvent.wheel(mobileSheetBody, {
      deltaY: -120
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(382);
      expect(sheet.className).toContain("mobile-sheet--medium");
    });
  });

  it("lowers the mobile sheet when pulling downward from the top of the sheet body", async () => {
    await openMobileProjectDetail({ viewportHeight: 1000 });

    const sheet = screen.getByLabelText("手机底部工作台");
    const dragZone = screen.getByLabelText("拖动手机底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 31,
      clientY: 700
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 31,
      clientY: 160
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 31,
      clientY: 160
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(1000);
      expect(sheet.className).toContain("mobile-sheet--expanded");
    });

    const mobileSheetBody = document.querySelector(".mobile-sheet__body");
    expect(mobileSheetBody).not.toBeNull();

    Object.defineProperty(mobileSheetBody, "scrollTop", {
      configurable: true,
      writable: true,
      value: 0
    });

    fireEvent.touchStart(mobileSheetBody, {
      touches: [
        {
          clientY: 220
        }
      ]
    });
    fireEvent.touchMove(mobileSheetBody, {
      touches: [
        {
          clientY: 620
        }
      ]
    });
    fireEvent.touchEnd(mobileSheetBody, {
      touches: []
    });

    await waitFor(() => {
      expect(Number.parseFloat(sheet.style.height)).toBe(382);
      expect(sheet.className).toContain("mobile-sheet--medium");
    });
  });

  it("lets the mobile detail sheet edit project basics and keep the main point synced with the map draft", async () => {
    const {
      loadProjectEditContext,
      saveProjectEditSessionMutation
    } = await openMobileProjectDetail();

    fireEvent.click(screen.getByTestId("project-edit-toggle"));

    await waitFor(() => {
      expect(loadProjectEditContext).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByLabelText("编辑主点经度 GCJ-02")).toHaveValue("117.3");
      expect(screen.getByLabelText("编辑主点纬度 GCJ-02")).toHaveValue("39.2");
    });

    const latestEditorState =
      mapController.setEditorState.mock.calls[
        mapController.setEditorState.mock.calls.length - 1
      ][0];
    expect(latestEditorState.boundary).toBeNull();
    expect(latestEditorState.boundaryCandidates).toEqual([]);
    expect(screen.getByRole("button", { name: "定位地图" })).toBeInTheDocument();
    expect(screen.queryByRole("group", { name: "边界编辑工具" })).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("编辑主点经度 GCJ-02"), {
      target: {
        value: "117.3888"
      }
    });

    await waitFor(() => {
      const nextEditorState =
        mapController.setEditorState.mock.calls[
          mapController.setEditorState.mock.calls.length - 1
        ][0];
      expect(nextEditorState.draftPoint).toEqual({
        longitude_gcj02: 117.3888,
        latitude_gcj02: 39.2
      });
    });

    await act(async () => {
      initializeProjectMap.lastOnEditDraftPointChange({
        longitude_gcj02: 117.3111,
        latitude_gcj02: 39.2111
      });
    });

    await waitFor(() => {
      expect(screen.getByLabelText("编辑主点经度 GCJ-02")).toHaveValue("117.3111");
      expect(screen.getByLabelText("编辑主点纬度 GCJ-02")).toHaveValue("39.2111");
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          point_draft: {
            longitude_gcj02: 117.3111,
            latitude_gcj02: 39.2111
          }
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("keeps the map focus action visible in mobile browse mode and refocuses the selected project", async () => {
    await openMobileProjectDetail();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "定位地图" })).toBeInTheDocument();
    });

    const priorCallCount = mapController.setSelectedProject.mock.calls.length;

    fireEvent.click(screen.getByRole("button", { name: "定位地图" }));

    await waitFor(() => {
      expect(mapController.setSelectedProject).toHaveBeenCalledTimes(priorCallCount + 1);
      expect(mapController.setSelectedProject).toHaveBeenLastCalledWith("project-2", {
        focus: true
      });
    });
  });

  it("supports mobile floorplan summary/detail editing plus photo upload and note creation", async () => {
    let projectDetail = buildProjectDetailFixture("project-2");
    const loadProjectDetail = vi.fn(async (projectId) => {
      if (projectId === "project-2") {
        return projectDetail;
      }
      return buildProjectDetailFixture(projectId);
    });
    const updateProjectFloorplanMutation = vi.fn(async (_projectId, floorplanId, payload) => {
      projectDetail = {
        ...projectDetail,
        media: {
          ...projectDetail.media,
          floorplans: projectDetail.media.floorplans.map((floorplan) =>
            floorplan.floorplan_id === floorplanId
              ? {
                  ...floorplan,
                  ...payload
                }
              : floorplan
          )
        }
      };
      return {};
    });
    const uploadProjectFloorplanPhotoMutation = vi.fn(async () => ({}));
    const createProjectFloorplanNoteMutation = vi.fn(async () => ({}));
    const saveProjectFloorplanEditSessionMutation = vi.fn(
      async (_projectId, floorplanId, payload) => {
        projectDetail = {
          ...projectDetail,
          media: {
            ...projectDetail.media,
            floorplans: projectDetail.media.floorplans.map((floorplan) =>
              floorplan.floorplan_id === floorplanId
                ? {
                    ...floorplan,
                    ...payload.floorplan
                  }
                : floorplan
            )
          }
        };
        return {};
      }
    );

    const { unmount } = await openMobileProjectDetail({
      createProjectFloorplanNoteMutation,
      loadProjectDetail,
      saveProjectFloorplanEditSessionMutation,
      updateProjectFloorplanMutation,
      uploadProjectFloorplanPhotoMutation
    });

    await waitFor(() => {
      expect(screen.getByLabelText("户型摘要")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-summary-edit-toggle"));
    });
    await waitFor(() => {
      expect(screen.getAllByLabelText("编辑户型名称")[0]).toHaveValue(
        PRIMARY_FLOORPLAN_TITLE
      );
    });
    fireEvent.change(screen.getAllByLabelText("编辑户型名称")[0], {
      target: { value: UPDATED_PRIMARY_FLOORPLAN_TITLE }
    });
    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-summary-save"));
    });

    await waitFor(() => {
      expect(updateProjectFloorplanMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          layout_name: UPDATED_PRIMARY_FLOORPLAN_TITLE
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
    await waitFor(() => {
      expect(screen.queryByLabelText("编辑户型名称")).not.toBeInTheDocument();
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: UPDATED_PRIMARY_FLOORPLAN_TITLE })
      ).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(
        screen.getByRole("button", { name: UPDATED_PRIMARY_FLOORPLAN_TITLE })
      );
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });
    await waitFor(() => {
      expect(screen.getByLabelText("编辑详情入户面积")).toHaveValue("81.9㎡");
    });
    expect(screen.queryByLabelText("编辑详情单价")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("编辑详情销售状态")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("编辑详情价格来源")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("编辑详情户型名称")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("编辑详情总面积"), {
      target: { value: "98.6㎡" }
    });
    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-save"));
    });

    await waitFor(() => {
      expect(saveProjectFloorplanEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          deleted_image_ids: [],
          deleted_note_ids: [],
          deleted_photo_ids: [],
          floorplan: expect.objectContaining({
            total_area_text: "98.6㎡"
          }),
          note_updates: []
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
    await waitFor(() => {
      expect(screen.getByLabelText("编辑详情总面积")).toHaveValue("98.6㎡");
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });

    const photoFile = new File(["photo"], "onsite.jpg", {
      type: "image/jpeg"
    });
    await act(async () => {
      fireEvent.change(screen.getByLabelText("上传实拍图文件"), {
        target: {
          files: [photoFile]
        }
      });
    });

    await waitFor(() => {
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          file: photoFile,
          title: ""
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    fireEvent.change(screen.getByLabelText("新增户型笔记"), {
      target: { value: "现场补充观察" }
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "添加户型笔记" }));
    });

    await waitFor(() => {
      expect(createProjectFloorplanNoteMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          body: "现场补充观察"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await act(async () => {
      unmount();
    });
  });

  it("allows deleting existing floorplan notes/photos only in overlay edit mode and includes deletions in the unified save payload", async () => {
    const saveProjectFloorplanEditSessionMutation = vi.fn(async () => ({}));

    await openMobileProjectDetail({
      saveProjectFloorplanEditSessionMutation
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });
    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    primeMobileFloorplanViewport(overlay);

    await act(async () => {
      fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));
    });

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });
    expect(screen.getByText("采光面不错")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "删除笔记 1" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", {
        name: "删除图片"
      })
    ).not.toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "删除笔记 1" })).toBeInTheDocument();
      expect(
        screen.getByRole("button", {
          name: "删除图片 1"
        })
      ).toBeInTheDocument();
      expect(screen.getByLabelText("编辑笔记 1")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "删除笔记 1" }));
    fireEvent.click(
      screen.getByRole("button", {
        name: "删除图片 1"
      })
    );

    await waitFor(() => {
      expect(screen.queryByLabelText("编辑笔记 1")).not.toBeInTheDocument();
      expect(screen.queryByText("采光面不错")).not.toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-save"));
    });

    await waitFor(() => {
      expect(saveProjectFloorplanEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          deleted_note_ids: [PRIMARY_FLOORPLAN_NOTE_ID],
          deleted_photo_ids: [SECONDARY_FLOORPLAN_PHOTO_ID]
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("keeps point-tab edit controls available until the mobile sheet collapses", async () => {
    await openMobileProjectDetail();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    primeMobileFloorplanViewport(overlay);

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });

    await act(async () => {
      fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));
    });

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        within(overlay).queryByRole("tablist", { name: "户型切换" })
      ).not.toBeInTheDocument();
      const spotTablist = within(overlay).getByRole("tablist", { name: "点位切换" });
      expect(within(spotTablist).getAllByRole("tab").length).toBeGreaterThan(0);
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
      expect(screen.getByLabelText("编辑笔记 1")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "删除图片 1" })).toBeInTheDocument();
    });

    const sheet = screen.getByLabelText("户型详情底部工作台");
    const dragZone = screen.getByLabelText("拖动户型详情底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 71,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 71,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 71,
      clientY: 1320
    });

    await waitFor(() => {
      expect(sheet.className).toContain("mobile-sheet--point-edit");
      expect(screen.getByRole("button", { name: "保存" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });
  });

  it("keeps the mobile sheet collapsed while dragging a spot in point-edit mode", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));
    });

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    const sheet = screen.getByLabelText("户型详情底部工作台");
    const dragZone = screen.getByLabelText("拖动户型详情底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 81,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 81,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 81,
      clientY: 1320
    });

    await waitFor(() => {
      expect(sheet.className).toContain("mobile-sheet--point-edit");
      expect(sheet.className).toContain("mobile-sheet--collapsed");
    });

    const markerButton = within(overlay).getByRole("button", {
      name: "选择点位 主卧窗边"
    });
    const initialLeft = markerButton.parentElement?.style.left || "";
    const initialTop = markerButton.parentElement?.style.top || "";

    await act(async () => {
      fireEvent.pointerDown(markerButton, {
        pointerId: 82,
        clientX: 96,
        clientY: 72,
        pointerType: "touch"
      });
      fireEvent.pointerMove(markerButton, {
        pointerId: 82,
        clientX: 220,
        clientY: 180,
        pointerType: "touch"
      });
      fireEvent.pointerUp(markerButton, {
        pointerId: 82,
        clientX: 220,
        clientY: 180,
        pointerType: "touch"
      });
    });

    await waitFor(() => {
      const movedMarkerButton = within(overlay).getByRole("button", {
        name: "选择点位 主卧窗边"
      });
      expect(sheet.className).toContain("mobile-sheet--point-edit");
      expect(sheet.className).toContain("mobile-sheet--collapsed");
      expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
      expect(movedMarkerButton.parentElement?.style.left).not.toBe(initialLeft);
      expect(movedMarkerButton.parentElement?.style.top).not.toBe(initialTop);
    });
  });

  it("locks the mobile sheet handle until point-edit mode exits", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });

    await act(async () => {
      fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));
    });

    const sheet = screen.getByLabelText("户型详情底部工作台");
    const dragZone = screen.getByLabelText("拖动户型详情底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 91,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 91,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 91,
      clientY: 1320
    });

    await waitFor(() => {
      expect(sheet.className).toContain("mobile-sheet--point-edit");
      expect(sheet.className).toContain("mobile-sheet--collapsed");
    });

    fireEvent.pointerDown(dragZone, {
      pointerId: 92,
      clientY: 1200
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 92,
      clientY: 640
    });

    expect(sheet.className).toContain("mobile-sheet--point-edit");
    expect(sheet.className).toContain("mobile-sheet--collapsed");
    expect(sheet.className).not.toContain("is-dragging");

    fireEvent.pointerUp(dragZone, {
      pointerId: 92,
      clientY: 640
    });

    await waitFor(() => {
      expect(sheet.className).toContain("mobile-sheet--point-edit");
      expect(sheet.className).toContain("mobile-sheet--collapsed");
    });

    fireEvent.click(screen.getByRole("button", { name: "退出编辑" }));

    await waitFor(() => {
      expect(sheet.className).not.toContain("mobile-sheet--point-edit");
      expect(sheet.className).toContain("mobile-sheet--medium");
    });
  });

  it("switches floorplans from the mobile floorplan overlay tabs", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    fireEvent.click(within(overlay).getByRole("tab", { name: /102/ }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: /102/ })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(within(overlay).getByText("洋房102平")).toBeInTheDocument();
    });
  });

  it("persists the mobile floorplan browsing state for refresh restore", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    fireEvent.click(within(overlay).getByRole("button", { name: "评测图" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "评测图" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
    });

    const reviewImage = within(overlay).getByAltText(
      /项目二 洋房89平 评测图/
    );
    Object.defineProperties(reviewImage, {
      naturalHeight: {
        configurable: true,
        value: 1200
      },
      naturalWidth: {
        configurable: true,
        value: 1600
      }
    });
    fireEvent.load(reviewImage);

    fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-pressed", "true");
    });

    const dragZone = screen.getByLabelText("拖动户型详情底部工作台");
    fireEvent.pointerDown(dragZone, {
      pointerId: 111,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 111,
      clientY: 1320
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 111,
      clientY: 1320
    });

    await waitFor(() => {
      expect(screen.getByLabelText("户型详情底部工作台").className).toContain(
        "mobile-sheet--collapsed"
      );
    });

    await waitFor(() => {
      expect(readWorkbenchSessionState()?.floorplan).toEqual(
        expect.objectContaining({
          activeImageIndex: 0,
          mobilePanelTab: "spot",
          mobileSheetHeight: 108,
          selectedFloorplanId: PRIMARY_FLOORPLAN_ID,
          selectedImageId: "project-2-image-review-89",
          selectedSpotId: SECONDARY_FLOORPLAN_SPOT_ID,
          viewerImageId: "project-2-image-review-89",
          viewerTransform: expect.objectContaining({
            scale: expect.any(Number),
            x: expect.any(Number),
            y: expect.any(Number)
          })
        })
      );
    });
  });

  it("allows deleting unlinked notes in overlay edit mode", async () => {
    const saveProjectFloorplanEditSessionMutation = vi.fn(async () => ({}));

    await openMobileProjectDetail({
      saveProjectFloorplanEditSessionMutation
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    });

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "信息" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(screen.getByLabelText("编辑未关联笔记 1")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "删除未关联笔记 1" })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "删除未关联笔记 1" }));

    await waitFor(() => {
      expect(screen.queryByLabelText("编辑未关联笔记 1")).not.toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("floorplan-overlay-save"));
    });

    await waitFor(() => {
      expect(saveProjectFloorplanEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          deleted_note_ids: [UNLINKED_FLOORPLAN_NOTE_ID]
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("allows deleting unlinked photos in overlay edit mode", async () => {
    const saveProjectFloorplanEditSessionMutation = vi.fn(async () => ({}));

    await openMobileProjectDetail({
      saveProjectFloorplanEditSessionMutation
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });
    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    primeMobileFloorplanViewport(overlay);

    await act(async () => {
      fireEvent.click(within(overlay).getByTestId("floorplan-overlay-edit-toggle"));
    });

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "信息" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        within(overlay).getByRole("button", { name: "删除未关联图片 1" })
      ).toBeInTheDocument();
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "删除未关联图片 1" }));

    await act(async () => {
      fireEvent.click(within(overlay).getByTestId("floorplan-overlay-save"));
    });

    await waitFor(() => {
      expect(saveProjectFloorplanEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          deleted_photo_ids: [UNLINKED_FLOORPLAN_PHOTO_ID]
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("opens a compact mobile building-sales overlay and switches buildings", async () => {
    await openMobileProjectDetail();

    await act(async () => {
      initializeProjectMap.lastOnSelectProjectBuilding?.(
        buildProjectDetailFixture("project-2").buildings[1]
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    const overlay = screen.getByLabelText("楼栋销售卡片");
    const overlayContent = document.querySelector(".building-sales-overlay__content");
    expect(overlayContent).not.toBeNull();
    expect(overlayContent.className).toContain("building-sales-overlay__content--compact");
    expect(within(overlay).getByRole("button", { name: "2#" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(within(overlay).getByRole("table", { name: "楼栋销售信息表" })).toBeInTheDocument();
    expect(within(overlay).getByLabelText("20F 1单元 2002 在售")).toBeInTheDocument();

    fireEvent.click(within(overlay).getByRole("button", { name: "1#" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "1#" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
    });
    expect(within(overlay).getByLabelText("16F 1单元 1601 锁定")).toBeInTheDocument();
  });

  it("opens a floorplan from mobile building sales and returns to the same building", async () => {
    await openMobileProjectDetail();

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
      expect(screen.getByLabelText("户型详情卡片")).toBeInTheDocument();
    });

    const floorplanOverlay = screen.getByLabelText("户型详情卡片");
    fireEvent.click(within(floorplanOverlay).getByRole("button", { name: "返回楼栋销售" }));

    await waitFor(() => {
      expect(screen.getByLabelText("楼栋销售卡片")).toBeInTheDocument();
    });

    expect(
      within(screen.getByLabelText("楼栋销售卡片")).getByRole("button", { name: "1#" })
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("lets mobile building-sales edit discard and save room-status drafts", async () => {
    const saveProjectBuildingSalesEditSessionMutation = vi.fn(async (projectId, payload) =>
      buildSavedBuildingSalesDetail(projectId, payload?.room_updates || [])
    );

    await openMobileProjectDetail({
      saveProjectBuildingSalesEditSessionMutation
    });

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

    fireEvent.click(within(overlay).getByRole("button", { name: "编辑" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "保存" })).toBeInTheDocument();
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
  });


  it("keeps project notes after floorplan summary and appends one note inline on mobile", async () => {
    const createProjectNoteMutation = vi.fn(async () => ({
      ...buildProjectDetailFixture("project-2"),
      notes: [
        {
          body: "河东改善盘，首看楼栋余量和噪音影响。",
          note_id: "project-2-project-note-1",
          sort_order: 0
        },
        {
          body: "移动端现场新增楼盘笔记",
          note_id: "project-2-project-note-2",
          sort_order: 1
        }
      ]
    }));

    await openMobileProjectDetail({ createProjectNoteMutation });

    const detailCard = screen.getByLabelText("项目详情");
    const floorplanHeading = within(detailCard).getByRole("heading", { name: "户型摘要" });
    const projectNotesHeading = within(detailCard).getByRole("heading", { name: "楼盘笔记" });
    expect(
      floorplanHeading.compareDocumentPosition(projectNotesHeading) &
        Node.DOCUMENT_POSITION_FOLLOWING
    ).toBeTruthy();

    fireEvent.change(within(detailCard).getByLabelText("新增楼盘笔记"), {
      target: { value: "移动端现场新增楼盘笔记" }
    });
    fireEvent.click(within(detailCard).getByRole("button", { name: "添加楼盘笔记" }));

    await waitFor(() => {
      expect(createProjectNoteMutation).toHaveBeenCalledWith(
        "project-2",
        {
          body: "移动端现场新增楼盘笔记"
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
      expect(within(detailCard).getByText("移动端现场新增楼盘笔记")).toBeInTheDocument();
      expect(within(detailCard).queryByText(/^笔记 1$/)).not.toBeInTheDocument();
    });
  });

  it("keeps mobile project-note edits draft-only until save and discards them on exit", async () => {
    const saveProjectEditSessionMutation = vi.fn(async (projectId, payload) => {
      const detail = buildProjectDetailFixture(projectId);
      return {
        ...detail,
        edit_revision: Number(detail.edit_revision || 0) + 1,
        notes: detail.notes
      };
    });
    const updateProjectNoteMutation = vi.fn(async (_projectId, _noteId, payload) => ({
      ...buildProjectDetailFixture("project-2"),
      notes: [
        {
          body: payload?.body || "",
          note_id: "project-2-project-note-1",
          sort_order: payload?.sort_order || 0
        }
      ]
    }));
    const deleteProjectNoteMutation = vi.fn(async () => ({
      ...buildProjectDetailFixture("project-2"),
      notes: []
    }));

    await openMobileProjectDetail({
      deleteProjectNoteMutation,
      saveProjectEditSessionMutation,
      updateProjectNoteMutation
    });

    const detailCard = screen.getByLabelText("项目详情");
    fireEvent.click(within(detailCard).getByRole("button", { name: "编辑" }));

    await waitFor(() => {
      expect(within(detailCard).getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });

    fireEvent.change(within(detailCard).getByLabelText("编辑楼盘笔记 1"), {
      target: { value: "移动端编辑中的楼盘笔记" }
    });
    fireEvent.click(within(detailCard).getByRole("button", { name: "删除楼盘笔记 1" }));

    await waitFor(() => {
      expect(within(detailCard).queryByLabelText("编辑楼盘笔记 1")).not.toBeInTheDocument();
      expect(within(detailCard).getByText("当前还没有楼盘笔记。")).toBeInTheDocument();
    });

    expect(saveProjectEditSessionMutation).not.toHaveBeenCalled();
    expect(updateProjectNoteMutation).not.toHaveBeenCalled();
    expect(deleteProjectNoteMutation).not.toHaveBeenCalled();

    fireEvent.click(within(detailCard).getByRole("button", { name: "退出编辑" }));

    await waitFor(() => {
      expect(within(detailCard).getByRole("button", { name: "编辑" })).toBeInTheDocument();
      expect(within(detailCard).getByText("河东改善盘，首看楼栋余量和噪音影响。")).toBeInTheDocument();
    });
  });

  it("saves mobile project-note edits and deletions through the shared project edit session", async () => {
    const saveProjectEditSessionMutation = vi.fn(async (projectId, payload) => {
      const detail = buildProjectDetailFixture(projectId);
      return {
        ...detail,
        edit_revision: Number(detail.edit_revision || 0) + 1,
        notes: detail.notes
      };
    });
    const updateProjectNoteMutation = vi.fn(async (_projectId, noteId, payload) => ({
      ...buildProjectDetailFixture("project-2"),
      notes: [
        {
          body: payload?.body || "",
          note_id: noteId,
          sort_order: payload?.sort_order || 0
        }
      ]
    }));

    await openMobileProjectDetail({
      saveProjectEditSessionMutation,
      updateProjectNoteMutation
    });

    const detailCard = screen.getByLabelText("项目详情");
    fireEvent.click(within(detailCard).getByRole("button", { name: "编辑" }));

    await waitFor(() => {
      expect(within(detailCard).getByRole("button", { name: "保存" })).toBeInTheDocument();
    });

    fireEvent.change(within(detailCard).getByLabelText("编辑楼盘笔记 1"), {
      target: { value: "保存后的移动端楼盘笔记" }
    });
    fireEvent.click(within(detailCard).getByRole("button", { name: "保存" }));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          building_point_drafts: [],
          field_overrides: expect.any(Object),
          point_draft: expect.any(Object)
        }),
        expect.objectContaining({
          env: expect.any(Object),
          expectedRevision: 0,
          leaseToken: expect.any(String)
        })
      );
    });

    await waitFor(() => {
      expect(updateProjectNoteMutation).toHaveBeenCalledWith(
        "project-2",
        "project-2-project-note-1",
        {
          body: "保存后的移动端楼盘笔记",
          sort_order: 0
        },
        expect.objectContaining({
          env: expect.any(Object),
          expectedRevision: 1,
          leaseToken: expect.any(String)
        })
      );
    });

    await waitFor(() => {
      expect(within(detailCard).getByDisplayValue("保存后的移动端楼盘笔记")).toBeInTheDocument();
    });
  });

  it("renders mobile spot markers and keeps the current spot stable across compact tab transitions", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);
    expect(within(overlay).getByRole("tab", { name: "信息" })).toHaveAttribute(
      "aria-selected",
      "true"
    );

    fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));

    await waitFor(() => {
      expect(
        within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-pressed", "true");
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    fireEvent.click(within(overlay).getByRole("tab", { name: "信息" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "信息" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(
        within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-pressed", "true");
    });

    fireEvent.click(within(overlay).getByRole("tab", { name: "点位" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "评测图" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "评测图" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
    });
    expect(within(overlay).queryByLabelText("显示点位层")).not.toBeInTheDocument();
    expect(
      within(overlay).getByRole("tab", { name: "选择点位 主卧窗边" })
    ).toHaveAttribute("aria-selected", "true");
    expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
    expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
      "退出编辑"
    );

    fireEvent.click(within(overlay).getByRole("button", { name: "户型图" }));
    primeMobileFloorplanViewport(overlay);

    await waitFor(() => {
      expect(
        within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-pressed", "true");
      expect(
        within(overlay).getByRole("tab", { name: "选择点位 主卧窗边" })
      ).toHaveAttribute("aria-selected", "true");
    });

    fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent("编辑");
    });
    expect(
      within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
    ).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });
    expect(
      within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
    ).toHaveAttribute("aria-pressed", "true");
  });

  it("shows a newly created mobile spot note immediately after the backend returns it", async () => {
    const createdNoteBody = "移动端点位新增后立即可见";
    let nextFloorplanState = JSON.parse(JSON.stringify(primaryProjectTwoFloorplan));
    const createProjectFloorplanNoteMutation = vi.fn(async (_projectId, _floorplanId, payload) => {
      const currentNotes = Array.isArray(nextFloorplanState.notes) ? nextFloorplanState.notes : [];
      nextFloorplanState = {
        ...nextFloorplanState,
        notes: [
          ...currentNotes,
          {
            body: payload.body,
            note_id: `project-2-floorplan-note-${currentNotes.length + 1}`,
            sort_order: currentNotes.length,
            spot_id: payload.spot_id ?? PRIMARY_FLOORPLAN_SPOT_ID
          }
        ]
      };
      return nextFloorplanState;
    });

    const overlay = await openMobileFloorplanOverlay({
      createProjectFloorplanNoteMutation,
      viewportHeight: 1000,
      viewportWidth: 390
    });

    primeMobileFloorplanViewport(overlay);

    fireEvent.click(within(overlay).getByRole("button", { name: "选择点位 主卧窗边" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-save")).toBeInTheDocument();
    });

    fireEvent.change(screen.getByLabelText("新增户型笔记"), {
      target: {
        value: createdNoteBody
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "添加户型笔记" }));

    await waitFor(() => {
      expect(createProjectFloorplanNoteMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          body: createdNoteBody,
          spot_id: SECONDARY_FLOORPLAN_SPOT_ID
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(within(overlay).getByDisplayValue(createdNoteBody)).toBeInTheDocument();
    });
  });

  it("creates mobile spots by long press and routes new content by the active mobile floorplan tab", async () => {
    let nextFloorplanState = JSON.parse(JSON.stringify(primaryProjectTwoFloorplan));
    const ensureReturnedSpot = (spotId) => {
      if (!spotId) {
        return;
      }

      const currentSpots = Array.isArray(nextFloorplanState.spots)
        ? nextFloorplanState.spots
        : [];
      if (currentSpots.some((spotItem) => spotItem?.spot_id === spotId)) {
        return;
      }

      nextFloorplanState = {
        ...nextFloorplanState,
        spots: [
          ...currentSpots,
          {
            angle_degrees: 0,
            sort_order: currentSpots.length,
            spot_id: spotId,
            title: "",
            x_norm: 0.5,
            y_norm: 0.5
          }
        ]
      };
    };
    const uploadProjectFloorplanPhotoMutation = vi.fn(async (_projectId, floorplanId, payload) => {
      ensureReturnedSpot(payload?.spot_id || null);
      const currentPhotos = Array.isArray(nextFloorplanState.photos)
        ? nextFloorplanState.photos
        : [];
      nextFloorplanState = {
        ...nextFloorplanState,
        floorplan_id: floorplanId,
        photos: [
          ...currentPhotos,
          {
            local_media_url: `/media/demo/floorplans/project-2/photos/upload-${currentPhotos.length + 1}.jpg`,
            photo_id: `project-2-floorplan-upload-${currentPhotos.length + 1}`,
            sort_order: currentPhotos.length,
            spot_id: payload?.spot_id || null,
            title: payload?.title || ""
          }
        ]
      };
      return nextFloorplanState;
    });
    const createProjectFloorplanNoteMutation = vi.fn(async (_projectId, floorplanId, payload) => {
      ensureReturnedSpot(payload?.spot_id || null);
      const currentNotes = Array.isArray(nextFloorplanState.notes)
        ? nextFloorplanState.notes
        : [];
      nextFloorplanState = {
        ...nextFloorplanState,
        floorplan_id: floorplanId,
        notes: [
          ...currentNotes,
          {
            body: payload?.body || "",
            note_id: `project-2-floorplan-note-${currentNotes.length + 1}`,
            sort_order: currentNotes.length,
            spot_id: payload?.spot_id || null
          }
        ]
      };
      return nextFloorplanState;
    });

    const overlay = await openMobileFloorplanOverlay({
      createProjectFloorplanNoteMutation,
      uploadProjectFloorplanPhotoMutation,
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    expect(
      within(overlay).queryByRole("button", { name: "从剪贴板获取实拍图" })
    ).not.toBeInTheDocument();

    const layoutImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);
    const layoutStage = layoutImage.parentElement;
    expect(layoutStage).not.toBeNull();

    vi.useFakeTimers();
    fireEvent.touchStart(layoutStage, {
      changedTouches: [
        {
          clientX: 180,
          clientY: 180,
          identifier: 31
        }
      ],
      touches: [
        {
          clientX: 180,
          clientY: 180,
          identifier: 31
        }
      ]
    });
    await act(async () => {
      vi.advanceTimersByTime(450);
    });
    fireEvent.touchEnd(layoutStage, {
      changedTouches: [
        {
          clientX: 180,
          clientY: 180,
          identifier: 31
        }
      ],
      touches: []
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(
        within(overlay).getByRole("button", { name: "在此新建点位" })
      ).toBeInTheDocument();
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "在此新建点位" }));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent("编辑");
      expect(within(overlay).getByRole("tab", { name: "点位" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
      expect(screen.queryByLabelText("编辑点位标题")).not.toBeInTheDocument();
    });

    const draftSpotButton = within(overlay).getByRole("button", { name: "选择点位 点位 3" });
    fireEvent.click(draftSpotButton);

    await waitFor(() => {
      expect(draftSpotButton).toHaveAttribute("aria-pressed", "true");
    });

    fireEvent.change(screen.getByLabelText("拍照上传实拍图文件"), {
      target: {
        files: [new File(["camera"], "mobile-camera.jpg", { type: "image/jpeg" })]
      }
    });

    await waitFor(() => {
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenCalledTimes(1);
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenLastCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          spot_id: null
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    fireEvent.change(screen.getByLabelText("新增户型笔记"), {
      target: {
        value: "移动端现场补充"
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "添加户型笔记" }));

    await waitFor(() => {
      expect(createProjectFloorplanNoteMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          body: "移动端现场补充"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    fireEvent.click(within(overlay).getByRole("tab", { name: "信息" }));

    await waitFor(() => {
      expect(within(overlay).getByRole("tab", { name: "信息" })).toHaveAttribute(
        "aria-selected",
        "true"
      );
    });

    fireEvent.change(screen.getByLabelText("上传实拍图文件"), {
      target: {
        files: [new File(["upload-2"], "mobile-unlinked.jpg", { type: "image/jpeg" })]
      }
    });

    await waitFor(() => {
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenCalledTimes(2);
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenLastCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          spot_id: null
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    fireEvent.change(screen.getByLabelText("新增户型笔记"), {
      target: {
        value: "未关联补充"
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "添加户型笔记" }));

    await waitFor(() => {
      expect(createProjectFloorplanNoteMutation).toHaveBeenLastCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          body: "未关联补充",
          spot_id: null
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("suppresses the native image context menu on mobile floorplan stage", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    const { layoutImage } = primeMobileFloorplanViewport(overlay);
    const contextMenuEvent = new MouseEvent("contextmenu", {
      bubbles: true,
      cancelable: true
    });

    const dispatchResult = layoutImage.dispatchEvent(contextMenuEvent);

    expect(dispatchResult).toBe(false);
    expect(contextMenuEvent.defaultPrevented).toBe(true);
  });

  it("opens the mobile create menu on mouse long press in compact viewport", async () => {
    const overlay = await openMobileFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    primeMobileFloorplanViewport(overlay);

    const layoutImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);
    const layoutStage = layoutImage.parentElement;
    expect(layoutStage).not.toBeNull();

    vi.useFakeTimers();
    fireEvent.pointerDown(layoutStage, {
      button: 0,
      clientX: 180,
      clientY: 180,
      pointerId: 71,
      pointerType: "mouse"
    });
    await act(async () => {
      vi.advanceTimersByTime(450);
    });
    fireEvent.pointerUp(layoutStage, {
      button: 0,
      clientX: 180,
      clientY: 180,
      pointerId: 71,
      pointerType: "mouse"
    });
    vi.useRealTimers();

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "在此新建点位" })).toBeInTheDocument();
    });
  });
});

import {
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildProjectDetailFixture } from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";

const projectTwoDetailFixture = buildProjectDetailFixture("project-2");
const projectTwoDisplayName = projectTwoDetailFixture.display_name;
const primaryProjectTwoFloorplan = projectTwoDetailFixture.media.floorplans[0];
const PRIMARY_FLOORPLAN_ID = primaryProjectTwoFloorplan.floorplan_id;
const PRIMARY_FLOORPLAN_TITLE = primaryProjectTwoFloorplan.layout_name;
const PRIMARY_FLOORPLAN_LAYOUT_IMAGE_SRC =
  primaryProjectTwoFloorplan.image_items.find((item) => item.kind === "layout")
    ?.local_media_url;
const PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC =
  primaryProjectTwoFloorplan.image_items.find((item) => item.kind === "review")
    ?.local_media_url;

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const primaryFloorplanLayoutAltPattern = new RegExp(
  `${escapeRegExp(projectTwoDisplayName)} ${escapeRegExp(PRIMARY_FLOORPLAN_TITLE)} 户型图`
);
const primaryFloorplanReviewAltPattern = new RegExp(
  `${escapeRegExp(projectTwoDisplayName)} ${escapeRegExp(PRIMARY_FLOORPLAN_TITLE)} 评测图`
);
const primaryFloorplanPreviewAltPattern = new RegExp(
  `${escapeRegExp(projectTwoDisplayName)} ${escapeRegExp(
    PRIMARY_FLOORPLAN_TITLE
  )} · 户型图 大图预览`
);

function extractScale(transform) {
  const match = String(transform).match(/scale\(([^)]+)\)/);
  return match ? Number.parseFloat(match[1]) : Number.NaN;
}

function extractTranslate(transform) {
  const match = String(transform).match(
    /translate3d\(([^,]+),\s*([^,]+),\s*([^)]+)\)/
  );

  return {
    x: match ? Number.parseFloat(match[1]) : Number.NaN,
    y: match ? Number.parseFloat(match[2]) : Number.NaN
  };
}

async function waitForWorkbenchReady() {
  await waitFor(() => {
    expect(initializeProjectMap).toHaveBeenCalledTimes(1);
  });
}

async function openProjectDetail(options = {}) {
  const renderResult = renderWorkbenchApp(options);

  await waitForWorkbenchReady();

  fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

  await waitFor(() => {
    expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
  });

  return renderResult;
}

async function openFloorplanOverlay(options = {}, buttonName = PRIMARY_FLOORPLAN_TITLE) {
  await openProjectDetail(options);

  fireEvent.click(screen.getByRole("button", { name: buttonName }));

  await waitFor(() => {
    expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
  });

  return screen.getByRole("dialog", { name: "户型详情卡片" });
}

describe("workbench floorplan", () => {
  it("opens a dedicated floorplan overlay when a floorplan title is clicked", async () => {
    const overlay = await openFloorplanOverlay();

    expect(screen.queryByText("户型资料")).not.toBeInTheDocument();
    expect(within(overlay).getByText("实拍图")).toBeInTheDocument();
    expect(within(overlay).getByText("笔记")).toBeInTheDocument();
    expect(within(overlay).getByRole("tab", { name: /89/ })).toBeInTheDocument();
    expect(within(overlay).getByRole("tab", { name: /102/ })).toBeInTheDocument();
    expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "选择户型图上传" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "选择评测图上传" })).toBeInTheDocument();
    expect(screen.getByLabelText("上传户型图文件")).toBeInTheDocument();
    expect(screen.getByLabelText("上传实拍图文件")).toBeInTheDocument();
    expect(screen.getByLabelText("新增户型笔记")).toBeInTheDocument();
    expect(within(overlay).getByText("入户面积")).toBeInTheDocument();
    expect(within(overlay).getByText("总面积")).toBeInTheDocument();
    expect(within(overlay).getByText("81.9㎡")).toBeInTheDocument();
    expect(within(overlay).getByText("96.8㎡")).toBeInTheDocument();
    expect(within(overlay).queryByText("户型结构")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("户型名称")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("面积")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("销售状态")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("单价")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("价格来源")).not.toBeInTheDocument();
    expect(within(overlay).getByAltText(primaryFloorplanLayoutAltPattern)).toHaveAttribute(
      "src",
      PRIMARY_FLOORPLAN_LAYOUT_IMAGE_SRC
    );
    expect(within(overlay).getByRole("button", { name: "户型图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    fireEvent.click(within(overlay).getByRole("button", { name: "评测图" }));
    expect(within(overlay).getByAltText(primaryFloorplanReviewAltPattern)).toHaveAttribute(
      "src",
      PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC
    );
    expect(within(overlay).getByRole("button", { name: "评测图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
  });

  it("opens the same floorplan overlay when the floorplan title is clicked", async () => {
    await openProjectDetail();

    fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));

    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    expect(overlay).toBeInTheDocument();
    expect(
      within(overlay).getByRole("heading", { name: PRIMARY_FLOORPLAN_TITLE })
    ).toBeInTheDocument();
  });

  it("renders the mobile floorplan overlay as an image-first scroll layout", async () => {
    const overlay = await openFloorplanOverlay(
      { viewportWidth: 390, viewportHeight: 1000 }
    );

    const overlayStage = overlay.querySelector(".floorplan-overlay__media--mobile-shell");
    const overlaySheet = overlay.querySelector(".mobile-sheet--floorplan");

    expect(overlay.className).toContain("floorplan-overlay--mobile-shell");
    expect(overlayStage).not.toBeNull();
    expect(overlaySheet).not.toBeNull();
    expect(overlay.style.getPropertyValue("--floorplan-mobile-image-height")).toBe(
      "clamp(280px, 61.8dvh, 480px)"
    );
    expect(overlay.style.getPropertyValue("--floorplan-mobile-sheet-height")).not.toBe("");
    expect(screen.queryByLabelText("调整户型详情上下布局")).not.toBeInTheDocument();
    expect(within(overlay).getByRole("button", { name: "关闭户型卡片" })).toBeInTheDocument();
    expect(
      within(overlay).getByLabelText("拖动户型详情底部工作台")
    ).toBeInTheDocument();
  });

  it("reuses the shared mobile sheet snap behavior inside the mobile floorplan overlay", async () => {
    const overlay = await openFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    const overlaySheet = overlay.querySelector(".mobile-sheet--floorplan");
    expect(overlaySheet).not.toBeNull();
    const dragZone = within(overlay).getByLabelText("拖动户型详情底部工作台");

    fireEvent.pointerDown(dragZone, {
      pointerId: 21,
      clientY: 220
    });
    fireEvent.pointerMove(dragZone, {
      pointerId: 21,
      clientY: 1180
    });
    fireEvent.pointerUp(dragZone, {
      pointerId: 21,
      clientY: 1180
    });

    await waitFor(() => {
      expect(overlaySheet.className).toContain("mobile-sheet--collapsed");
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });
  });

  it("cycles floorplan images from left and right arrow controls inside the overlay", async () => {
    const overlay = await openFloorplanOverlay();

    expect(within(overlay).getByRole("button", { name: "户型图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(within(overlay).getByRole("button", { name: "下一张户型图片" }));
    expect(within(overlay).getByRole("button", { name: "评测图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(within(overlay).getByAltText(primaryFloorplanReviewAltPattern)).toHaveAttribute(
      "src",
      PRIMARY_FLOORPLAN_REVIEW_IMAGE_SRC
    );

    fireEvent.click(within(overlay).getByRole("button", { name: "上一张户型图片" }));
    expect(within(overlay).getByRole("button", { name: "户型图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(within(overlay).getByAltText(primaryFloorplanLayoutAltPattern)).toHaveAttribute(
      "src",
      PRIMARY_FLOORPLAN_LAYOUT_IMAGE_SRC
    );
  });

  it("keeps legacy floorplan fallback media semantics aligned with layout then review", async () => {
    await openProjectDetail({
      loadProjectDetail: vi.fn(async (projectId) => ({
        ...buildProjectDetailFixture(projectId),
        media: {
          floorplan_count: 1,
          photo_count: 0,
          floorplans: [
            {
              layout_name: "建面 128㎡",
              layout_structure: "4室2厅2卫",
              layout_area_text: "建面 128㎡",
              local_media_url: "/media/demo/floorplans/project-2/legacy-layout.jpg",
              detail_media_url: "/media/demo/floorplans/project-2/legacy-review.png"
            }
          ],
          photos: []
        }
      }))
    });

    fireEvent.click(screen.getByRole("button", { name: /建面 128㎡/ }));

    const overlay = screen.getByRole("dialog", { name: "户型详情卡片" });
    expect(within(overlay).getByRole("button", { name: "户型图" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );
    expect(
      within(overlay).getByAltText(/项目二 建面 128㎡ 户型图/)
    ).toHaveAttribute("src", "/media/demo/floorplans/project-2/legacy-layout.jpg");

    fireEvent.click(within(overlay).getByRole("button", { name: "评测图" }));

    expect(
      within(overlay).getByAltText(/项目二 建面 128㎡ 评测图/)
    ).toHaveAttribute("src", "/media/demo/floorplans/project-2/legacy-review.png");
  });

  it("supports zoom controls inside the focused image preview", async () => {
    const floorplanOverlay = await openFloorplanOverlay();

    fireEvent.click(
      within(floorplanOverlay).getByRole("button", {
        name: `放大查看户型图 ${PRIMARY_FLOORPLAN_TITLE}`
      })
    );

    const lightbox = screen.getByRole("dialog", { name: "图片预览" });
    const previewImage = within(lightbox).getByAltText(primaryFloorplanPreviewAltPattern);
    const scaleOutput = within(lightbox).getByLabelText("图片缩放百分比");

    expect(scaleOutput).toHaveTextContent("100%");

    fireEvent.click(within(lightbox).getByRole("button", { name: "放大图片" }));
    expect(scaleOutput).toHaveTextContent("125%");
    expect(previewImage.style.transform).toContain("scale(1.25)");

    fireEvent.click(within(lightbox).getByRole("button", { name: "重置图片视图" }));
    expect(scaleOutput).toHaveTextContent("100%");
    expect(previewImage.style.transform).toContain("scale(1)");
  });

  it("supports zoom and drag directly inside the floorplan overlay", async () => {
    const overlay = await openFloorplanOverlay();

    const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
    const overlayImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);
    const overlayStage = overlay.querySelector(".floorplan-overlay__image-stage");
    const overlayScale = within(overlay).getByLabelText("卡片图片缩放百分比");

    expect(overlayStage).not.toBeNull();
    Object.defineProperties(overlayViewport, {
      clientWidth: {
        configurable: true,
        value: 460
      },
      clientHeight: {
        configurable: true,
        value: 360
      }
    });
    Object.defineProperties(overlayImage, {
      naturalWidth: {
        configurable: true,
        value: 1600
      },
      naturalHeight: {
        configurable: true,
        value: 1200
      }
    });

    fireEvent.load(overlayImage);
    fireEvent(window, new Event("resize"));

    expect(overlayScale).toHaveTextContent("100%");
    fireEvent.click(within(overlay).getByRole("button", { name: "放大卡片图片" }));

    await waitFor(() => {
      expect(overlayScale).toHaveTextContent("125%");
      expect(overlayStage.style.transform).toContain("scale(1.25)");
    });

    fireEvent.pointerDown(overlayViewport, {
      pointerId: 7,
      clientX: 120,
      clientY: 90
    });
    fireEvent.pointerMove(overlayViewport, {
      pointerId: 7,
      clientX: 170,
      clientY: 130
    });
    fireEvent.pointerUp(overlayViewport, {
      pointerId: 7,
      clientX: 170,
      clientY: 130
    });

    await waitFor(() => {
      expect(overlayStage.style.transform).toContain("translate3d(50px,");
      expect(overlayStage.style.transform).toContain("scale(1.25)");
    });
  });

  it("lets the mobile floorplan stage pan upward under the bottom sheet occlusion", async () => {
    const overlay = await openFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
    const overlayImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);
    const overlayStage = overlay.querySelector(".floorplan-overlay__image-stage");
    const overlaySheet = overlay.querySelector(".mobile-sheet--floorplan");

    expect(overlayStage).not.toBeNull();
    expect(overlaySheet).not.toBeNull();

    Object.defineProperties(overlayViewport, {
      clientWidth: {
        configurable: true,
        value: 320
      },
      clientHeight: {
        configurable: true,
        value: 520
      }
    });
    Object.defineProperties(overlayImage, {
      naturalWidth: {
        configurable: true,
        value: 800
      },
      naturalHeight: {
        configurable: true,
        value: 1300
      }
    });

    overlayViewport.getBoundingClientRect = () => ({
      bottom: 640,
      height: 520,
      left: 0,
      right: 320,
      top: 120,
      width: 320,
      x: 0,
      y: 120,
      toJSON: () => ({})
    });
    overlaySheet.getBoundingClientRect = () => ({
      bottom: 1000,
      height: 580,
      left: 0,
      right: 390,
      top: 420,
      width: 390,
      x: 0,
      y: 420,
      toJSON: () => ({})
    });

    fireEvent.load(overlayImage);
    fireEvent(window, new Event("resize"));

    fireEvent.pointerDown(overlayViewport, {
      pointerId: 29,
      clientX: 180,
      clientY: 280
    });
    fireEvent.pointerMove(overlayViewport, {
      pointerId: 29,
      clientX: 180,
      clientY: 220
    });
    fireEvent.pointerUp(overlayViewport, {
      pointerId: 29,
      clientX: 180,
      clientY: 220
    });

    await waitFor(() => {
      expect(extractTranslate(overlayStage.style.transform).y).toBeLessThan(-20);
    });
  });

  it("keeps the detail drawer focused on overview and floorplan content", async () => {
    await openProjectDetail();

    const detailCard = screen.getByLabelText("项目详情");
    expect(within(detailCard).queryByText("媒体预览")).not.toBeInTheDocument();
    expect(within(detailCard).queryByRole("button", { name: /打开相册/ })).not.toBeInTheDocument();
    expect(within(detailCard).getByText("户型摘要")).toBeInTheDocument();
    expect(within(detailCard).queryByAltText(primaryFloorplanLayoutAltPattern)).not.toBeInTheDocument();
    expect(within(detailCard).queryByText("南北通透")).not.toBeInTheDocument();
    fireEvent.click(screen.getByTestId("floorplan-summary-edit-toggle"));
    expect(within(detailCard).queryByLabelText("编辑户型销售状态")).not.toBeInTheDocument();
    expect(within(detailCard).queryByLabelText("编辑户型单价")).not.toBeInTheDocument();
    expect(within(detailCard).queryByLabelText("编辑户型价格来源")).not.toBeInTheDocument();
  });

  it("keeps all current-spot floorplan photos in the strip while the lightbox still navigates the full set", async () => {
    await openFloorplanOverlay({
      loadProjectDetail: vi.fn(async (projectId) => {
        if (projectId !== "project-2") {
          return buildProjectDetailFixture(projectId);
        }

        const detail = buildProjectDetailFixture(projectId);
        return {
          ...detail,
          media: {
            ...detail.media,
            floorplans: [
              {
                ...detail.media.floorplans[0],
                photos: [
                  {
                    photo_id: "project-2-floorplan-photo-1",
                    title: "现场 1",
                    local_media_url: "/media/demo/floorplans/project-2/photos/01.jpg",
                    spot_id: "project-2-floorplan-spot-89-1"
                  },
                  {
                    photo_id: "project-2-floorplan-photo-2",
                    title: "现场 2",
                    local_media_url: "/media/demo/floorplans/project-2/photos/02.jpg",
                    spot_id: "project-2-floorplan-spot-89-1"
                  },
                  {
                    photo_id: "project-2-floorplan-photo-3",
                    title: "现场 3",
                    local_media_url: "/media/demo/floorplans/project-2/photos/03.jpg",
                    spot_id: "project-2-floorplan-spot-89-1"
                  },
                  {
                    photo_id: "project-2-floorplan-photo-4",
                    title: "现场 4",
                    local_media_url: "/media/demo/floorplans/project-2/photos/04.jpg",
                    spot_id: "project-2-floorplan-spot-89-1"
                  },
                  {
                    photo_id: "project-2-floorplan-photo-5",
                    title: "现场 5",
                    local_media_url: "/media/demo/floorplans/project-2/photos/05.jpg",
                    spot_id: "project-2-floorplan-spot-89-1"
                  }
                ]
              }
            ]
          }
        };
      })
    });

    await waitFor(() => {
      expect(
        within(
          within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByLabelText(
            "当前点位实拍图列表"
          )
        ).getAllByRole("button", {
          name: /查看实拍图 现场/
        })
      ).toHaveLength(5);
    });

    expect(
      within(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByLabelText(
          "当前点位实拍图列表"
        )
      ).getAllByRole("button", {
        name: /查看实拍图 现场/
      })
    ).toHaveLength(5);

    fireEvent.click(
      within(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByLabelText(
          "当前点位实拍图"
        )
      ).getAllByRole("button", { name: "查看实拍图 现场 1" })[0]
    );

    const lightbox = screen.getByRole("dialog", { name: "图片预览" });
    expect(
      within(lightbox).getByText(`${projectTwoDisplayName} · 客厅阳台 · 1/5`)
    ).toBeInTheDocument();
    fireEvent.click(within(lightbox).getByRole("button", { name: "下一张相册图片" }));
    fireEvent.click(within(lightbox).getByRole("button", { name: "下一张相册图片" }));
    fireEvent.click(within(lightbox).getByRole("button", { name: "下一张相册图片" }));
    expect(
      within(lightbox).getByText(`${projectTwoDisplayName} · 客厅阳台 · 4/5`)
    ).toBeInTheDocument();
    expect(
      within(lightbox).getByAltText(/项目二 现场 4 大图预览/)
    ).toBeInTheDocument();
  });

  it("patches newly uploaded floorplan photos into the current detail cache without reloading project detail", async () => {
    let projectDetail = {
      ...buildProjectDetailFixture("project-2"),
      media: {
        ...buildProjectDetailFixture("project-2").media,
        floorplans: [
          {
            ...buildProjectDetailFixture("project-2").media.floorplans[0],
            photos: [
              {
                photo_id: "project-2-floorplan-photo-1",
                spot_id: "project-2-floorplan-spot-89-1",
                title: "现场 1",
                local_media_url: "/media/demo/floorplans/project-2/photos/01.jpg"
              }
            ]
          }
        ]
      }
    };
    const loadProjectDetail = vi.fn(async (projectId) =>
      projectId === "project-2"
        ? structuredClone(projectDetail)
        : buildProjectDetailFixture(projectId)
    );
    const uploadProjectFloorplanPhotoMutation = vi.fn(async () => {
      const nextFloorplan = {
        ...projectDetail.media.floorplans[0],
        photos: [
          ...projectDetail.media.floorplans[0].photos,
          {
            photo_id: "project-2-floorplan-photo-89-new",
            spot_id: "project-2-floorplan-spot-89-1",
            title: "现场 2",
            local_media_url: "/media/demo/floorplans/project-2/photos/02.jpg"
          }
        ]
      };
      projectDetail = {
        ...projectDetail,
        media: {
          ...projectDetail.media,
          floorplans: [nextFloorplan]
        }
      };
      return structuredClone(nextFloorplan);
    });

    const overlay = await openFloorplanOverlay({
      loadProjectDetail,
      uploadProjectFloorplanPhotoMutation
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "客厅阳台" }));
    expect(within(overlay).getByText("1 张")).toBeInTheDocument();
    expect(within(overlay).getAllByRole("button", { name: /查看实拍图/ })).toHaveLength(2);

    const photoFile = new File(["photo"], "onsite-02.jpg", {
      type: "image/jpeg"
    });
    const detailRequestCountBeforeUpload = loadProjectDetail.mock.calls.length;
    await fireEvent.change(screen.getByLabelText("上传实拍图文件"), {
      target: {
        files: [photoFile]
      }
    });

    await waitFor(() => {
      expect(uploadProjectFloorplanPhotoMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          file: photoFile,
          spot_id: "project-2-floorplan-spot-89-1",
          title: ""
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(loadProjectDetail.mock.calls.length).toBe(detailRequestCountBeforeUpload);
      expect(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByText("2 张")).toBeInTheDocument();
      expect(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getAllByRole("button", {
          name: /查看实拍图/
        })
      ).toHaveLength(3);
    });

    fireEvent.click(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", { name: "关闭户型卡片" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "户型详情卡片" })).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));

    await waitFor(() => {
      expect(loadProjectDetail.mock.calls.length).toBe(detailRequestCountBeforeUpload);
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
      expect(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByText("2 张")).toBeInTheDocument();
      expect(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getAllByRole("button", {
          name: /查看实拍图/
        })
      ).toHaveLength(3);
    });
  });

  it("reuses cached project detail when reopening the floorplan overlay from an already open project detail card", async () => {
    const loadProjectDetail = vi.fn(async (projectId) => buildProjectDetailFixture(projectId));

    await openProjectDetail({
      loadProjectDetail
    });

    fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));

    const detailRequestCountAfterFirstOpen = loadProjectDetail.mock.calls.length;

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    fireEvent.click(
      within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", {
        name: "客厅阳台"
      })
    );

    await waitFor(() => {
      expect(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByText("1 张")).toBeInTheDocument();
    });

    fireEvent.click(
      within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", {
        name: "关闭户型卡片"
      })
    );

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "户型详情卡片" })).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));

    await waitFor(() => {
      expect(loadProjectDetail.mock.calls.length).toBe(detailRequestCountAfterFirstOpen);
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    fireEvent.click(
      within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", {
        name: "客厅阳台"
      })
    );

    await waitFor(() => {
      expect(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByText("1 张")).toBeInTheDocument();
      expect(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getAllByRole("button", {
          name: /查看实拍图/
        })
      ).toHaveLength(2);
    });
  });

  it("keeps spot-linked notes in the current context and defaults new notes to that spot", async () => {
    const createProjectFloorplanNoteMutation = vi.fn(async () => ({}));
    const overlay = await openFloorplanOverlay({
      createProjectFloorplanNoteMutation
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "主卧窗边" }));

    expect(within(overlay).getByText("采光面不错")).toBeInTheDocument();
    expect(within(overlay).queryByText(/^笔记 1$/)).not.toBeInTheDocument();
    expect(within(overlay).queryByText("门口收纳得现场确认")).not.toBeInTheDocument();

    fireEvent.click(within(overlay).getByRole("button", { name: /未关联内容/ }));
    expect(within(overlay).getByText("门口收纳得现场确认")).toBeInTheDocument();

    fireEvent.change(within(overlay).getByLabelText("新增户型笔记"), {
      target: { value: "补充观察" }
    });
    fireEvent.click(within(overlay).getByRole("button", { name: "添加户型笔记" }));

    await waitFor(() => {
      expect(createProjectFloorplanNoteMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          body: "补充观察",
          spot_id: "project-2-floorplan-spot-89-2"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("updates a floorplan decision tag from the overlay and refreshes project counts", async () => {
    const updateProjectFloorplanDecisionTagMutation = vi.fn(
      async (_projectId, floorplanId, payload) => ({
        decision_tag: payload?.decision_tag ?? null,
        decision_tag_counts: {
          follow: 1,
          important: 0,
          sprint: 1
        },
        floorplan_id: floorplanId,
        project_id: "project-2"
      })
    );
    const overlay = await openFloorplanOverlay({
      updateProjectFloorplanDecisionTagMutation
    });

    expect(within(overlay).getByRole("button", { name: "重点" })).toHaveAttribute(
      "aria-pressed",
      "true"
    );

    fireEvent.click(within(overlay).getByRole("button", { name: "冲刺" }));

    await waitFor(() => {
      expect(updateProjectFloorplanDecisionTagMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        {
          decision_tag: "sprint"
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(within(overlay).getByRole("button", { name: "冲刺" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );
    });

    const projectTwoCard = screen.getByRole("button", { name: /项目二/ });
    expect(within(projectTwoCard).getByText("关注 1")).toBeInTheDocument();
    expect(within(projectTwoCard).getByText("冲刺 1")).toBeInTheDocument();
    expect(within(projectTwoCard).queryByText("重点 1")).not.toBeInTheDocument();
  });

  it("creates a new spot from browse mode and immediately enters overlay edit mode", async () => {
    const overlay = await openFloorplanOverlay();
    const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
    const overlayImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);

    Object.defineProperties(overlayViewport, {
      clientWidth: {
        configurable: true,
        value: 800
      },
      clientHeight: {
        configurable: true,
        value: 560
      }
    });
    overlayViewport.getBoundingClientRect = () => ({
      bottom: 560,
      height: 560,
      left: 0,
      right: 800,
      top: 0,
      width: 800,
      x: 0,
      y: 0
    });
    Object.defineProperties(overlayImage, {
      naturalWidth: {
        configurable: true,
        value: 2000
      },
      naturalHeight: {
        configurable: true,
        value: 1400
      }
    });
    fireEvent.load(overlayImage);
    fireEvent(window, new Event("resize"));

    expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent("编辑");

    fireEvent.click(within(overlay).getByRole("button", { name: "创建点位" }));

    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
      expect(within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByLabelText("编辑点位标题")).toBeInTheDocument();
      expect(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", {
          name: "点位 3"
        })
      ).toHaveAttribute("aria-pressed", "true");
      expect(
        within(screen.getByRole("dialog", { name: "户型详情卡片" })).getByRole("button", {
          name: "选择点位 点位 3"
        })
      ).toBeInTheDocument();
    });
  });

  it("reads clipboard images into the currently selected spot", async () => {
    const uploadProjectFloorplanPhotoMutation = vi.fn(async () => ({}));
    const originalClipboard = navigator.clipboard;
    const clipboardRead = vi.fn(async () => [
      {
        getType: vi.fn(async () => new Blob(["clip"], { type: "image/png" })),
        types: ["image/png"]
      }
    ]);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: {
        read: clipboardRead
      }
    });

    try {
      const overlay = await openFloorplanOverlay({
        uploadProjectFloorplanPhotoMutation
      });

      fireEvent.click(within(overlay).getByRole("button", { name: "主卧窗边" }));
      fireEvent.click(
        within(overlay).getByRole("button", { name: "从剪贴板获取实拍图" })
      );

      await waitFor(() => {
        expect(clipboardRead).toHaveBeenCalledTimes(1);
        expect(uploadProjectFloorplanPhotoMutation).toHaveBeenCalledWith(
          "project-2",
          PRIMARY_FLOORPLAN_ID,
          expect.objectContaining({
            file: expect.any(File),
            spot_id: "project-2-floorplan-spot-89-2",
            title: ""
          }),
          expect.objectContaining({
            env: expect.any(Object)
          })
        );
      });
    } finally {
      Object.defineProperty(navigator, "clipboard", {
        configurable: true,
        value: originalClipboard
      });
    }
  });

  it("keeps photo-to-spot linkage and overlay alignment state in the desktop editor", async () => {
    const saveProjectFloorplanEditSessionMutation = vi.fn(async () => ({}));
    const overlay = await openFloorplanOverlay({
      saveProjectFloorplanEditSessionMutation
    });
    const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
    const overlayImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);

    Object.defineProperties(overlayViewport, {
      clientWidth: {
        configurable: true,
        value: 800
      },
      clientHeight: {
        configurable: true,
        value: 560
      }
    });
    overlayViewport.getBoundingClientRect = () => ({
      bottom: 560,
      height: 560,
      left: 0,
      right: 800,
      top: 0,
      width: 800,
      x: 0,
      y: 0
    });
    Object.defineProperties(overlayImage, {
      naturalWidth: {
        configurable: true,
        value: 2000
      },
      naturalHeight: {
        configurable: true,
        value: 1400
      }
    });
    fireEvent.load(overlayImage);
    fireEvent(window, new Event("resize"));

    expect(
      within(overlay).getByRole("button", { name: "选择点位 客厅阳台" })
    ).toBeInTheDocument();

    fireEvent.click(within(overlay).getByRole("button", { name: "主卧窗边" }));
    expect(
      within(overlay).getByRole("button", { name: "选择点位 主卧窗边" })
    ).toHaveAttribute("aria-pressed", "true");

    fireEvent.click(screen.getByTestId("floorplan-overlay-edit-toggle"));
    await waitFor(() => {
      expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
        "退出编辑"
      );
    });

    const spotMarker = within(overlay).getByRole("button", { name: "选择点位 主卧窗边" });
    expect(within(overlay).queryByText("74%")).not.toBeInTheDocument();
    expect(within(overlay).queryByText("32%")).not.toBeInTheDocument();
    expect(within(overlay).queryByRole("button", { name: "左移" })).not.toBeInTheDocument();
    expect(within(overlay).queryByRole("button", { name: "右移" })).not.toBeInTheDocument();
    expect(within(overlay).queryByRole("button", { name: "上移" })).not.toBeInTheDocument();
    expect(within(overlay).queryByRole("button", { name: "下移" })).not.toBeInTheDocument();
    expect(within(overlay).queryByRole("slider")).not.toBeInTheDocument();
    expect(
      within(overlay).getByText(
        "选中点位后，可直接在左侧户型图上拖动圆点调整位置、拖动箭头调整朝向，也可点击目标位置落点。"
      )
    ).toBeInTheDocument();

    fireEvent.pointerDown(spotMarker, {
      pointerId: 7,
      clientX: 520,
      clientY: 250
    });
    fireEvent.pointerMove(spotMarker, {
      pointerId: 7,
      clientX: 480,
      clientY: 224
    });
    fireEvent.pointerUp(spotMarker, {
      pointerId: 7,
      clientX: 480,
      clientY: 224
    });

    const spotRotateHandle = within(overlay).getByRole("button", {
      name: "调整点位 主卧窗边 朝向"
    });

    fireEvent.pointerDown(spotRotateHandle, {
      pointerId: 8,
      clientX: 520,
      clientY: 224
    });
    fireEvent.pointerMove(spotRotateHandle, {
      pointerId: 8,
      clientX: 480,
      clientY: 120
    });
    fireEvent.pointerUp(spotRotateHandle, {
      pointerId: 8,
      clientX: 480,
      clientY: 120
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "评测图" }));
    expect(within(overlay).queryByLabelText("水平镜像")).not.toBeInTheDocument();
    const reviewImage = within(overlay).getByAltText(primaryFloorplanReviewAltPattern);
    Object.defineProperties(reviewImage, {
      naturalWidth: {
        configurable: true,
        value: 2000
      },
      naturalHeight: {
        configurable: true,
        value: 1400
      }
    });
    fireEvent.load(reviewImage);
    fireEvent(window, new Event("resize"));
    fireEvent.change(within(overlay).getByLabelText("显示点位层"), {
      target: { checked: true }
    });
    const overlayFrame = await waitFor(() =>
      within(overlay).getByLabelText("拖动点位层位置")
    );
    expect(Number.parseFloat(overlayFrame.style.width)).toBeLessThan(500);
    expect(Number.parseFloat(overlayFrame.style.height)).toBeLessThan(360);
    fireEvent.pointerDown(overlayFrame, {
      pointerId: 10,
      clientX: 360,
      clientY: 180
    });
    fireEvent.pointerMove(overlayFrame, {
      pointerId: 10,
      clientX: 392,
      clientY: 206
    });
    fireEvent.pointerUp(overlayFrame, {
      pointerId: 10,
      clientX: 392,
      clientY: 206
    });
    const overlayScaleHandle = within(overlay).getByRole("button", {
      name: "缩放点位层范围"
    });
    fireEvent.pointerDown(overlayScaleHandle, {
      pointerId: 11,
      clientX: 480,
      clientY: 260
    });
    fireEvent.pointerMove(overlayScaleHandle, {
      pointerId: 11,
      clientX: 520,
      clientY: 300
    });
    fireEvent.pointerUp(overlayScaleHandle, {
      pointerId: 11,
      clientX: 520,
      clientY: 300
    });

    fireEvent.click(within(overlay).getByRole("button", { name: "户型图" }));
    fireEvent.click(within(overlay).getByRole("button", { name: /未关联内容/ }));
    expect(within(overlay).getByText("未关联实拍图")).toBeInTheDocument();
    fireEvent.click(within(overlay).getByRole("button", { name: "创建点位" }));
    expect(within(overlay).getByText("未关联实拍图")).toBeInTheDocument();
    fireEvent.change(within(overlay).getByLabelText("编辑点位标题"), {
      target: { value: "餐客厅过道" }
    });
    fireEvent.click(
      within(overlay).getByLabelText("选中实拍图 待归类照片")
    );
    fireEvent.click(within(overlay).getByRole("button", { name: "关联到当前点位" }));
    fireEvent.click(screen.getByTestId("floorplan-overlay-save"));

    await waitFor(() => {
      expect(saveProjectFloorplanEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.any(Object),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
    expect(screen.getByTestId("floorplan-overlay-edit-toggle")).toHaveTextContent(
      "退出编辑"
    );
    const savedPayload = saveProjectFloorplanEditSessionMutation.mock.calls.at(-1)?.[2];
    const reviewOverlayUpdate = savedPayload.image_overlay_updates.find(
      (item) => item.image_id === "project-2-image-review-89"
    );
    expect(reviewOverlayUpdate.visible).toBe(true);
    expect(reviewOverlayUpdate.offset_x_norm).toBeLessThan(0.02);
    expect(reviewOverlayUpdate.offset_y_norm).toBeLessThan(0.04);
    expect(reviewOverlayUpdate.scale).toBeGreaterThan(0.96);
    expect(reviewOverlayUpdate.scale).toBeLessThan(1.5);
    expect(savedPayload.photo_spot_updates).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          photo_id: "project-2-floorplan-photo-89-3"
        })
      ])
    );
    expect(savedPayload.spots).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          title: "主卧窗边"
        }),
        expect.objectContaining({
          title: "餐客厅过道"
        })
      ])
    );
  });

  it("lets the focused image preview pan after zooming in", async () => {
    const floorplanOverlay = await openFloorplanOverlay();

    fireEvent.click(
      within(floorplanOverlay).getByRole("button", {
        name: `放大查看户型图 ${PRIMARY_FLOORPLAN_TITLE}`
      })
    );

    const lightbox = screen.getByRole("dialog", { name: "图片预览" });
    const previewViewport = within(lightbox).getByLabelText("图片查看器");
    const previewImage = within(lightbox).getByAltText(primaryFloorplanPreviewAltPattern);

    Object.defineProperties(previewViewport, {
      clientWidth: {
        configurable: true,
        value: 800
      },
      clientHeight: {
        configurable: true,
        value: 560
      }
    });
    Object.defineProperties(previewImage, {
      naturalWidth: {
        configurable: true,
        value: 2000
      },
      naturalHeight: {
        configurable: true,
        value: 1400
      }
    });

    fireEvent.load(previewImage);
    fireEvent(window, new Event("resize"));

    fireEvent.click(within(lightbox).getByRole("button", { name: "放大图片" }));

    await waitFor(() => {
      expect(previewImage.style.transform).toContain("scale(1.25)");
    });

    fireEvent.pointerDown(previewViewport, {
      pointerId: 1,
      clientX: 100,
      clientY: 100
    });
    fireEvent.pointerMove(previewViewport, {
      pointerId: 1,
      clientX: 160,
      clientY: 140
    });
    fireEvent.pointerUp(previewViewport, {
      pointerId: 1,
      clientX: 160,
      clientY: 140
    });

    await waitFor(() => {
      expect(previewImage.style.transform).toContain("translate3d(60px, 40px, 0)");
      expect(previewImage.style.transform).toContain("scale(1.25)");
    });
  });

  it("keeps mobile floorplan interaction inside the stage without a fullscreen entry", async () => {
    const overlay = await openFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    fireEvent.click(within(overlay).getByAltText(primaryFloorplanLayoutAltPattern));
    expect(screen.queryByRole("dialog", { name: "图片预览" })).not.toBeInTheDocument();
    expect(
      within(overlay).queryByRole("button", { name: /放大查看户型图/ })
    ).not.toBeInTheDocument();
    expect(within(overlay).getByRole("button", { name: "关闭户型卡片" })).toBeInTheDocument();
  });

  it("supports pinch zoom directly on the mobile floorplan stage", async () => {
    const overlay = await openFloorplanOverlay({
      viewportWidth: 390,
      viewportHeight: 1000
    });

    const overlayViewport = within(overlay).getByLabelText("卡片图片查看器");
    const overlayImage = within(overlay).getByAltText(primaryFloorplanLayoutAltPattern);
    const overlayStage = overlay.querySelector(".floorplan-overlay__image-stage");

    expect(overlayStage).not.toBeNull();

    Object.defineProperties(overlayViewport, {
      clientWidth: {
        configurable: true,
        value: 360
      },
      clientHeight: {
        configurable: true,
        value: 720
      }
    });
    overlayViewport.getBoundingClientRect = () => ({
      width: 360,
      height: 720,
      top: 90,
      right: 410,
      bottom: 810,
      left: 50,
      x: 50,
      y: 90,
      toJSON: () => ({})
    });
    Object.defineProperties(overlayImage, {
      naturalWidth: {
        configurable: true,
        value: 360
      },
      naturalHeight: {
        configurable: true,
        value: 720
      }
    });

    fireEvent.load(overlayImage);
    fireEvent(window, new Event("resize"));

    fireEvent.pointerDown(overlayViewport, {
      pointerId: 101,
      pointerType: "touch",
      clientX: 150,
      clientY: 310
    });
    fireEvent.pointerDown(overlayViewport, {
      pointerId: 102,
      pointerType: "touch",
      clientX: 190,
      clientY: 310
    });
    fireEvent.pointerMove(overlayViewport, {
      pointerId: 101,
      pointerType: "touch",
      clientX: 130,
      clientY: 310
    });
    fireEvent.pointerMove(overlayViewport, {
      pointerId: 102,
      pointerType: "touch",
      clientX: 210,
      clientY: 310
    });
    fireEvent.pointerUp(overlayViewport, {
      pointerId: 101,
      pointerType: "touch",
      clientX: 130,
      clientY: 310
    });
    fireEvent.pointerUp(overlayViewport, {
      pointerId: 102,
      pointerType: "touch",
      clientX: 210,
      clientY: 310
    });

    await waitFor(() => {
      const translate = extractTranslate(overlayStage.style.transform);
      expect(extractScale(overlayStage.style.transform)).toBeCloseTo(2, 3);
      expect(translate.x).toBeCloseTo(60, 3);
      expect(translate.y).toBeCloseTo(140, 3);
    });
  });

  it("supports desktop floorplan summary editing for create and delete flows", async () => {
    let projectDetail = buildProjectDetailFixture("project-2");
    const loadProjectDetail = vi.fn(async (projectId) =>
      projectId === "project-2"
        ? structuredClone(projectDetail)
        : buildProjectDetailFixture(projectId)
    );
    const createProjectFloorplanMutation = vi.fn(async (_projectId, payload) => {
      projectDetail = {
        ...projectDetail,
        media: {
          ...projectDetail.media,
          floorplan_count: projectDetail.media.floorplans.length + 1,
          floorplans: [
            ...projectDetail.media.floorplans,
            {
              floorplan_id: "project-2-floorplan-2",
              layout_name: payload.layout_name,
              layout_structure: payload.layout_structure,
              layout_area_text: payload.layout_area_text,
              sale_status: payload.sale_status,
              price_total_effective_text: payload.price_total_effective_text,
              price_unit_text: payload.price_unit_text,
              building_distribution_text: payload.building_distribution_text,
              price_total_effective_source: payload.price_total_effective_source,
              image_items: [],
              photos: [],
              notes: [],
              layout_tags: []
            }
          ]
        }
      };
      return {};
    });
    const deleteProjectFloorplanMutation = vi.fn(async (_projectId, floorplanId) => {
      projectDetail = {
        ...projectDetail,
        media: {
          ...projectDetail.media,
          floorplan_count: Math.max(projectDetail.media.floorplans.length - 1, 0),
          floorplans: projectDetail.media.floorplans.filter(
            (floorplan) => floorplan.floorplan_id !== floorplanId
          )
        }
      };
    });

    await openProjectDetail({
      createProjectFloorplanMutation,
      deleteProjectFloorplanMutation,
      loadProjectDetail
    });

    await waitFor(() => {
      expect(screen.getByLabelText("户型摘要")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("floorplan-summary-edit-toggle"));
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "新增户型" })
      ).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "新增户型" }));

    const draftNameInputs = screen.getAllByLabelText("编辑户型名称");
    const draftStructureInputs = screen.getAllByLabelText("编辑户型结构");
    const draftAreaInputs = screen.getAllByLabelText("编辑户型面积");
    const draftPriceInputs = screen.getAllByLabelText("编辑户型总价");
    const draftBuildingInputs = screen.getAllByLabelText("编辑户型楼栋分布");

    fireEvent.change(draftNameInputs[draftNameInputs.length - 1], {
      target: { value: "建面 118㎡" }
    });
    fireEvent.change(draftStructureInputs[draftStructureInputs.length - 1], {
      target: { value: "4室2厅2卫" }
    });
    fireEvent.change(draftAreaInputs[draftAreaInputs.length - 1], {
      target: { value: "建面 118㎡" }
    });
    fireEvent.change(draftPriceInputs[draftPriceInputs.length - 1], {
      target: { value: "338万元/套" }
    });
    fireEvent.change(draftBuildingInputs[draftBuildingInputs.length - 1], {
      target: { value: "6#, 8#" }
    });

    fireEvent.click(
      screen.getByRole("button", { name: `删除户型 ${PRIMARY_FLOORPLAN_TITLE}` })
    );
    fireEvent.click(screen.getByTestId("floorplan-summary-save"));

    await waitFor(() => {
      expect(deleteProjectFloorplanMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(createProjectFloorplanMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          building_distribution_text: "6#, 8#",
          layout_area_text: "建面 118㎡",
          layout_name: "建面 118㎡",
          layout_structure: "4室2厅2卫",
          price_total_effective_text: "338万元/套"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      const floorplanSection = screen.getByLabelText("户型摘要");
      expect(within(floorplanSection).getByText("建面 118㎡")).toBeInTheDocument();
      expect(within(floorplanSection).queryByText(PRIMARY_FLOORPLAN_TITLE)).not.toBeInTheDocument();
    });
  });
});

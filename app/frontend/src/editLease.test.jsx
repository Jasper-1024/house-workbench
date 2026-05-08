import {
  act,
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildLeaseFixture } from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";
import { writeEditLeaseSession } from "./lib/editLeaseSession.js";
import { updateWorkbenchSessionState } from "./lib/workbenchSessionState.js";
import { buildProjectDetailFixture } from "./test/workbenchFixtures.js";

const projectTwoDetailFixture = buildProjectDetailFixture("project-2");
const primaryProjectTwoFloorplan = projectTwoDetailFixture.media.floorplans[0];
const PRIMARY_FLOORPLAN_ID = primaryProjectTwoFloorplan.floorplan_id;
const PRIMARY_FLOORPLAN_TITLE = primaryProjectTwoFloorplan.layout_name;

async function waitForWorkbenchReady() {
  await waitFor(() => {
    expect(initializeProjectMap).toHaveBeenCalledTimes(1);
  });
  await waitFor(() => {
    expect(screen.getByRole("button", { name: /项目二/ })).toBeInTheDocument();
  });
}

describe("edit lease integration", () => {
  it("stays in browse mode and surfaces the occupancy error when the project edit lease is unavailable", async () => {
    const acquireEditLeaseMutation = vi.fn(async () => {
      const error = new Error("编辑模式当前由 alice 占用，请稍后再试。");
      error.status = 409;
      error.payload = {
        detail: "编辑模式当前由 alice 占用，请稍后再试。",
        holder_user: "alice"
      };
      throw error;
    });

    const { loadProjectEditContext } = renderWorkbenchApp({
      acquireEditLeaseMutation
    });

    await waitForWorkbenchReady();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /项目二/ }));
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("project-edit-toggle"));
    });

    const detailCard = screen.getByLabelText("项目详情");
    await waitFor(() => {
      expect(
        within(detailCard).getByText("编辑模式当前由 alice 占用，请稍后再试。")
      ).toBeInTheDocument();
    });

    expect(screen.queryByLabelText("编辑项目名称")).not.toBeInTheDocument();
    expect(within(detailCard).getByTestId("project-edit-toggle")).toHaveTextContent(
      "编辑"
    );
    expect(loadProjectEditContext).not.toHaveBeenCalled();
  });

  it("restores project edit mode only after a successful lease renewal", async () => {
    updateWorkbenchSessionState({
      projectEditMode: true,
      selectedProjectId: "project-2"
    });
    writeEditLeaseSession({
      clientId: "lease-client-1",
      leaseToken: "lease-123",
      renewIntervalSeconds: 30
    });

    const renewEditLeaseMutation = vi.fn(async () => buildLeaseFixture());
    const { loadProjectEditContext } = renderWorkbenchApp({
      renewEditLeaseMutation
    });

    await waitForWorkbenchReady();

    await waitFor(() => {
      expect(renewEditLeaseMutation).toHaveBeenCalled();
      expect(loadProjectEditContext).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    expect(screen.getByLabelText("编辑项目名称")).toHaveValue("项目二");
    expect(screen.getByTestId("project-edit-toggle")).toHaveTextContent("退出编辑");
  });

  it("falls back to browse mode when the stored lease cannot be renewed after refresh", async () => {
    updateWorkbenchSessionState({
      projectEditMode: true,
      selectedProjectId: "project-2"
    });
    writeEditLeaseSession({
      clientId: "lease-client-1",
      leaseToken: "lease-123",
      renewIntervalSeconds: 30
    });

    const renewEditLeaseMutation = vi.fn(async () => {
      throw new Error("编辑锁已失效");
    });
    const { loadProjectEditContext } = renderWorkbenchApp({
      renewEditLeaseMutation
    });

    await waitForWorkbenchReady();

    const detailCard = await screen.findByLabelText("项目详情");
    expect(within(detailCard).getByTestId("project-edit-toggle")).toHaveTextContent(
      "编辑"
    );
    expect(screen.queryByLabelText("编辑项目名称")).not.toBeInTheDocument();
    expect(loadProjectEditContext).not.toHaveBeenCalled();
  });

  it("keeps image, photo, and note append flows available outside edit mode after an occupied-lock rejection", async () => {
    const acquireEditLeaseMutation = vi.fn(async () => {
      throw new Error("编辑模式当前由 alice 占用，请稍后再试。");
    });
    const createProjectFloorplanNoteMutation = vi.fn(async () => ({}));
    const uploadProjectFloorplanImageMutation = vi.fn(async () => ({}));
    const uploadProjectFloorplanPhotoMutation = vi.fn(async () => ({}));

    renderWorkbenchApp({
      acquireEditLeaseMutation,
      createProjectFloorplanNoteMutation,
      uploadProjectFloorplanImageMutation,
      uploadProjectFloorplanPhotoMutation
    });

    await waitForWorkbenchReady();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /项目二/ }));
    });

    await waitFor(() => {
      expect(screen.getByLabelText("项目详情")).toBeInTheDocument();
    });

    await act(async () => {
      fireEvent.click(screen.getByTestId("project-edit-toggle"));
    });

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: PRIMARY_FLOORPLAN_TITLE }));
    });

    await waitFor(() => {
      expect(screen.getByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
    });

    const layoutFile = new File(["layout"], "layout.jpg", {
      type: "image/jpeg"
    });
    await act(async () => {
      fireEvent.change(screen.getByLabelText("上传户型图文件"), {
        target: {
          files: [layoutFile]
        }
      });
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

    fireEvent.change(screen.getByLabelText("新增户型笔记"), {
      target: { value: "现场补充观察" }
    });
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "添加户型笔记" }));
    });

    await waitFor(() => {
      expect(uploadProjectFloorplanImageMutation).toHaveBeenCalledWith(
        "project-2",
        PRIMARY_FLOORPLAN_ID,
        expect.objectContaining({
          file: layoutFile,
          kind: "layout"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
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
  });
});

import {
  act,
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  buildProjectBuildingsFixture,
  buildProjectDetailFixture,
  buildProjectEditContextFixture,
  projectListItems
} from "./test/workbenchFixtures.js";
import {
  initializeProjectMap,
  mapController,
  renderWorkbenchApp
} from "./test/workbenchHarness.jsx";

function getLatestEditorState() {
  return mapController.setEditorState.mock.calls[
    mapController.setEditorState.mock.calls.length - 1
  ]?.[0];
}

async function waitForWorkbenchReady() {
  await waitFor(() => {
    expect(initializeProjectMap).toHaveBeenCalledTimes(1);
  });
}

async function openProjectEditor(options = {}) {
  const renderResult = renderWorkbenchApp(options);

  await waitForWorkbenchReady();

  fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

  await waitFor(() => {
    expect(screen.getByTestId("project-edit-toggle")).toBeInTheDocument();
  });

  fireEvent.click(screen.getByTestId("project-edit-toggle"));

  await waitFor(() => {
    expect(screen.getByTestId("project-edit-save")).toBeInTheDocument();
  });

  return renderResult;
}

describe("workbench project editing", () => {
  it("hides area and source fields while replacing total price with the project sales summary", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    const detailCard = await screen.findByLabelText("项目详情");
    const salesSummaryCell = within(detailCard).getByText("成交率").closest("div");

    expect(salesSummaryCell).toHaveTextContent("余 5/16 · 成交 56%");
    expect(within(detailCard).queryByText("总价")).not.toBeInTheDocument();
    expect(within(detailCard).queryByText("面积范围")).not.toBeInTheDocument();
    expect(within(detailCard).queryByText("来源")).not.toBeInTheDocument();
  });

  it("keeps a save slot reserved before entering edit mode so action buttons stay aligned", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

    const detailCard = await screen.findByLabelText("项目详情");

    expect(detailCard.querySelector(".detail-card__action-placeholder--save")).not.toBeNull();
    expect(screen.queryByTestId("project-edit-save")).not.toBeInTheDocument();

    fireEvent.click(screen.getByTestId("project-edit-toggle"));

    await waitFor(() => {
      expect(detailCard.querySelector(".detail-card__action-placeholder--save")).toBeNull();
      expect(screen.getByTestId("project-edit-save")).toBeInTheDocument();
    });
  });

  it("opens a local draft from the map callback and only persists it after save", async () => {
    const createdProjectListItem = {
      project_id: "project-created",
      display_name: "待命名小区",
      fang_alias: null,
      district: "河北区",
      address: null,
      sale_status: null,
      price_unit_yuan_per_sqm: null,
      price_unit_text: null,
      price_total_text: null,
      finish_date: null,
      finish_year: null,
      longitude_gcj02: 117.2555,
      latitude_gcj02: 39.1355,
      longitude_wgs84: 117.2491,
      latitude_wgs84: 39.1344
    };
    const createProjectMutation = vi.fn(async () => ({
      project_id: "project-created"
    }));
    const saveProjectEditSessionMutation = vi.fn(async (projectId, payload) => ({
      active_boundary_override: null,
      boundary: null,
      boundary_candidate_groups: [],
      boundary_candidates: [],
      boundary_draft: null,
      current_fields: {
        address: payload.field_overrides.address,
        area_range_text: payload.field_overrides.area_range_text,
        display_name: payload.field_overrides.display_name || "待命名小区",
        district: payload.field_overrides.district,
        fang_alias: payload.field_overrides.fang_alias,
        finish_date: payload.field_overrides.finish_date,
        finish_year: null,
        house_type_text: payload.field_overrides.house_type_text,
        metro_commute_targets: payload.field_overrides.metro_commute_targets ?? [],
        metro_commute_hub_code: payload.field_overrides.metro_commute_hub_code ?? "",
        metro_commute_minutes: payload.field_overrides.metro_commute_minutes ?? "",
        metro_station_name: payload.field_overrides.metro_station_name ?? "",
        metro_walking_distance_meters:
          payload.field_overrides.metro_walking_distance_meters ?? "",
        price_total_text: payload.field_overrides.price_total_text,
        price_unit_text: payload.field_overrides.price_unit_text,
        sale_status: payload.field_overrides.sale_status
      },
      current_point: {
        coordinate_source: "local_project_editor_manual",
        coordinate_status: "manual_override",
        latitude_gcj02: payload.point_draft.latitude_gcj02,
        longitude_gcj02: payload.point_draft.longitude_gcj02
      },
      display_name: payload.field_overrides.display_name || "待命名小区",
      project_id: projectId,
      selected_boundary_candidate_id: null,
      selected_boundary_group_id: null,
      source_boundary: null,
      source_fields: {
        address: "",
        area_range_text: "",
        display_name: "",
        district: payload.field_overrides.district,
        fang_alias: "",
        finish_date: "",
        finish_year: null,
        house_type_text: "",
        metro_commute_targets: [],
        metro_commute_hub_code: "",
        metro_commute_minutes: "",
        metro_station_name: "",
        metro_walking_distance_meters: "",
        price_total_text: "",
        price_unit_text: "",
        sale_status: ""
      },
      source_point: {
        coordinate_source: "local_project_create_draft",
        coordinate_status: "manual_draft",
        latitude_gcj02: payload.point_draft.latitude_gcj02,
        longitude_gcj02: payload.point_draft.longitude_gcj02
      }
    }));
    const loadProjectList = vi
      .fn()
      .mockResolvedValueOnce(projectListItems)
      .mockResolvedValueOnce([...projectListItems, createdProjectListItem]);
    const loadProjectDetail = vi.fn(async (projectId) => {
      if (projectId === "project-created") {
        return {
          ...createdProjectListItem,
          area_range_text: null,
          house_type_text: null,
          media: {
            floorplan_count: 0,
            photo_count: 0,
            floorplans: [],
            photos: []
          },
          room_status_preview: null
        };
      }

      return null;
    });

    const { loadProjectEditContext } = renderWorkbenchApp({
      createProjectMutation,
      loadProjectDetail,
      loadProjectList,
      saveProjectEditSessionMutation
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(1);
      expect(initializeProjectMap).toHaveBeenCalledTimes(1);
    });

    await act(async () => {
      initializeProjectMap.lastOnRequestCreateProject({
        district: "河北区",
        latitude_gcj02: 39.1355,
        longitude_gcj02: 117.2555
      });
    });

    expect(createProjectMutation).not.toHaveBeenCalled();
    expect(saveProjectEditSessionMutation).not.toHaveBeenCalled();
    expect(screen.getByTestId("project-edit-toggle")).toHaveTextContent("退出编辑");
    expect(screen.getByTestId("project-edit-save")).toBeInTheDocument();
    expect(screen.queryByLabelText("编辑区域")).not.toBeInTheDocument();
    expect(within(screen.getByLabelText("项目详情")).getByText("河北区")).toBeInTheDocument();
    expect(screen.getByLabelText("编辑主点经度 GCJ-02")).toHaveValue("117.2555");
    expect(screen.getByLabelText("编辑主点纬度 GCJ-02")).toHaveValue("39.1355");

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(createProjectMutation).toHaveBeenCalledWith(
        {
          district: "河北区",
          latitude_gcj02: 39.1355,
          longitude_gcj02: 117.2555
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-created",
        expect.objectContaining({
          field_overrides: expect.objectContaining({
            district: "河北区"
          }),
          point_draft: {
            latitude_gcj02: 39.1355,
            longitude_gcj02: 117.2555
          }
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(loadProjectList).toHaveBeenCalledTimes(2);
      expect(loadProjectDetail).toHaveBeenCalledWith(
        "project-created",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    expect(mapController.setSelectedProject).toHaveBeenLastCalledWith("project-created");
    expect(loadProjectEditContext).not.toHaveBeenCalled();
  });

  it("closes an untouched local draft when exiting edit mode without saving", async () => {
    const createProjectMutation = vi.fn(async () => ({
      project_id: "project-created"
    }));

    renderWorkbenchApp({
      createProjectMutation
    });

    await waitForWorkbenchReady();

    await act(async () => {
      initializeProjectMap.lastOnRequestCreateProject({
        district: "河北区",
        latitude_gcj02: 39.1355,
        longitude_gcj02: 117.2555
      });
    });

    expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    expect(createProjectMutation).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "退出编辑" }));

    await waitFor(() => {
      expect(screen.queryByLabelText("项目详情")).not.toBeInTheDocument();
    });

    expect(createProjectMutation).not.toHaveBeenCalled();
    expect(mapController.setSelectedProject).toHaveBeenLastCalledWith(null);
  });

  it("keeps direct GCJ-02 point inputs and map draft updates synchronized in desktop edit mode", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(screen.getByLabelText("编辑主点经度 GCJ-02")).toHaveValue("117.3");
      expect(screen.getByLabelText("编辑主点纬度 GCJ-02")).toHaveValue("39.2");
    });

    fireEvent.change(screen.getByLabelText("编辑主点经度 GCJ-02"), {
      target: {
        value: "117.3888"
      }
    });

    await waitFor(() => {
      expect(getLatestEditorState().draftPoint).toEqual({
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

  it("includes dragged building point drafts in the unified project save payload", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState()).toEqual(
        expect.objectContaining({
          buildingPointDrafts: expect.arrayContaining([
            expect.objectContaining({
              building_id: "project-2:building:1"
            })
          ]),
          onEditBuildingPointDraftChange: expect.any(Function)
        })
      );
    });

    await act(async () => {
      getLatestEditorState().onEditBuildingPointDraftChange({
        building_id: "project-2:building:1",
        longitude_gcj02: 117.3011,
        latitude_gcj02: 39.2011
      });
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          building_point_drafts: expect.arrayContaining([
            expect.objectContaining({
              building_id: "project-2:building:1",
              longitude_gcj02: 117.3011,
              latitude_gcj02: 39.2011
            })
          ])
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("adds a new building draft and persists its name and point in the unified save payload", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    fireEvent.click(screen.getByRole("button", { name: "新增楼栋" }));

    await waitFor(() => {
      expect(getLatestEditorState().buildingPointDrafts).toHaveLength(3);
    });

    const buildingNameInputs = screen.getAllByLabelText("编辑楼栋名称");
    fireEvent.change(buildingNameInputs[2], {
      target: {
        value: "3#"
      }
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          building_point_drafts: expect.arrayContaining([
            expect.objectContaining({
              building_name: "3#",
              is_new: true,
              latitude_gcj02: expect.any(Number),
              longitude_gcj02: expect.any(Number)
            })
          ])
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("keeps sales buildings available for fallback marker drafting when edit context omits them", async () => {
    const loadProjectDetail = vi.fn(async (projectId) => buildProjectDetailFixture(projectId));
    const loadProjectEditContext = vi.fn(async (projectId) => {
      if (projectId !== "project-2") {
        return buildProjectEditContextFixture(projectId);
      }

      const buildings = buildProjectBuildingsFixture(projectId);
      return buildProjectEditContextFixture(projectId, {
        buildings: [buildings[0]]
      });
    });

    await openProjectEditor({
      loadProjectDetail,
      loadProjectEditContext
    });

    await waitFor(() => {
      expect(getLatestEditorState()).toEqual(
        expect.objectContaining({
          buildingPointDrafts: expect.arrayContaining([
            expect.objectContaining({
              building_id: "project-2:building:1"
            }),
            expect.objectContaining({
              building_id: "project-2:building:2"
            })
          ])
        })
      );
    });

    const buildingPointDrafts = getLatestEditorState().buildingPointDrafts;
    expect(buildingPointDrafts).toHaveLength(2);

    const secondBuildingDraft = buildingPointDrafts.find(
      (item) => item?.building_id === "project-2:building:2"
    );
    expect(secondBuildingDraft).toEqual(
      expect.objectContaining({
        latitude_gcj02: expect.any(Number),
        longitude_gcj02: expect.any(Number)
      })
    );
  });

  it("uses the latest project edit revision when saving dragged building points", async () => {
    const loadProjectDetail = vi.fn(async (projectId) =>
      buildProjectDetailFixture(projectId, {
        edit_revision: 1
      })
    );
    const loadProjectEditContext = vi.fn(async (projectId) =>
      buildProjectEditContextFixture(projectId, {
        edit_revision: 3
      })
    );
    const saveProjectEditSessionMutation = vi.fn(
      async (projectId, payload, options = {}) =>
        buildProjectEditContextFixture(projectId, {
          edit_revision: Number(options.expectedRevision ?? 0) + 1
        })
    );

    await openProjectEditor({
      loadProjectDetail,
      loadProjectEditContext,
      saveProjectEditSessionMutation
    });

    await waitFor(() => {
      expect(getLatestEditorState()).toEqual(
        expect.objectContaining({
          onEditBuildingPointDraftChange: expect.any(Function)
        })
      );
    });

    await act(async () => {
      getLatestEditorState().onEditBuildingPointDraftChange({
        building_id: "project-2:building:1",
        longitude_gcj02: 117.3011,
        latitude_gcj02: 39.2011
      });
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.any(Object),
        expect.objectContaining({
          expectedRevision: 3
        })
      );
    });

    await act(async () => {
      getLatestEditorState().onEditBuildingPointDraftChange({
        building_id: "project-2:building:1",
        longitude_gcj02: 117.3022,
        latitude_gcj02: 39.2022
      });
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(
        saveProjectEditSessionMutation.mock.calls[
          saveProjectEditSessionMutation.mock.calls.length - 1
        ][2]
      ).toEqual(
        expect.objectContaining({
          expectedRevision: 4
        })
      );
    });
  });

  it("keeps desktop edits local until save and commits one unified edit payload", async () => {
    const {
      loadProjectEditContext,
      saveProjectEditSessionMutation
    } = await openProjectEditor();

    await waitFor(() => {
      expect(loadProjectEditContext).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "定位地图" })).toBeInTheDocument();
      expect(screen.getByText("编辑模式")).toBeInTheDocument();
      expect(screen.queryByLabelText("项目编辑几何")).not.toBeInTheDocument();
    });

    await waitFor(() => {
      expect(getLatestEditorState()).toEqual(
        expect.objectContaining({
          enabled: true,
          onDeleteBoundaryCandidate: expect.any(Function),
          onSelectBoundaryCandidate: expect.any(Function),
          projectId: "project-2"
        })
      );
    });

    const latestEditorState = getLatestEditorState();

    fireEvent.change(screen.getByLabelText("编辑项目名称"), {
      target: {
        value: "项目二（本地修订）"
      }
    });

    await act(async () => {
      initializeProjectMap.lastOnEditDraftPointChange({
        longitude_gcj02: 117.2264,
        latitude_gcj02: 39.2211
      });
      latestEditorState.onSelectBoundaryCandidate("boundary-2");
      latestEditorState.onDeleteBoundaryCandidate("boundary-1");
    });

    expect(saveProjectEditSessionMutation).not.toHaveBeenCalled();
    expect(screen.getByLabelText("编辑项目名称")).toHaveValue("项目二（本地修订）");

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          building_point_drafts: [],
          deleted_boundary_candidate_ids: ["boundary-1"],
          field_overrides: expect.objectContaining({
            address: "河东区测试地址",
            area_range_text: "99-128㎡",
            display_name: "项目二（本地修订）",
            district: "河东区",
            fang_alias: "誉东苑,海河府",
            finish_date: "2028-12",
            house_type_text: "三居",
            price_total_text: "500-800万元/套",
            price_unit_text: "42000元/㎡",
            sale_status: "待售"
          }),
          point_draft: {
            longitude_gcj02: 117.2264,
            latitude_gcj02: 39.2211
          },
          selected_boundary_candidate_id: "boundary-2"
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("编辑项目名称")).toHaveValue("项目二（本地修订）");
      expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });

    expect(loadProjectEditContext).toHaveBeenCalledTimes(1);
    expect(mapController.upsertProject).toHaveBeenLastCalledWith(
      expect.objectContaining({
        project_id: "project-2",
        display_name: "项目二（本地修订）",
        longitude_gcj02: 117.2264,
        latitude_gcj02: 39.2211
      })
    );

    await waitFor(() => {
      expect(getLatestEditorState().boundaryCandidates).toEqual([
        expect.objectContaining({
          candidate_id: "boundary-2",
          review_status: "accepted"
        })
      ]);
    });
  });

  it("edits metro structured fields with a live preview and includes them in the save payload", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    expect(screen.getByLabelText("编辑最近地铁站")).toHaveValue("顺驰桥");
    expect(screen.getByLabelText("编辑步行距离（米）")).toHaveValue("200");
    expect(screen.getByLabelText("编辑通勤目标名称 1")).toHaveValue("天津");
    expect(screen.getByLabelText("编辑通勤目标分钟 1")).toHaveValue("25");
    expect(screen.getByLabelText("编辑通勤目标名称 2")).toHaveValue("天津西");
    expect(screen.getByLabelText("编辑通勤目标分钟 2")).toHaveValue("29");
    expect(screen.getAllByText("顺驰桥 200m/天津 28min 天津西 32min 天津北 34min").length).toBeGreaterThan(0);

    fireEvent.change(screen.getByLabelText("编辑最近地铁站"), {
      target: { value: "直沽" }
    });
    fireEvent.change(screen.getByLabelText("编辑步行距离（米）"), {
      target: { value: "468" }
    });
    fireEvent.change(screen.getByLabelText("编辑通勤目标名称 1"), {
      target: { value: "公司" }
    });
    fireEvent.change(screen.getByLabelText("编辑通勤目标分钟 1"), {
      target: { value: "19" }
    });
    fireEvent.click(screen.getAllByRole("button", { name: "删除目标" })[1]);

    expect(screen.getAllByText("直沽 468m/公司 25min 天津北 37min").length).toBeGreaterThan(0);

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          field_overrides: expect.objectContaining({
            metro_station_name: "直沽",
            metro_walking_distance_meters: "468",
            metro_commute_targets: [
              {
                target_code: "tj",
                target_label: "公司",
                commute_minutes: "19"
              },
              {
                target_code: "tjb",
                target_label: "天津北",
                commute_minutes: "31"
              }
            ]
          })
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(screen.getByLabelText("编辑最近地铁站")).toHaveValue("直沽");
      expect(screen.getByLabelText("编辑步行距离（米）")).toHaveValue("468");
      expect(screen.getByLabelText("编辑通勤目标名称 1")).toHaveValue("公司");
      expect(screen.getByLabelText("编辑通勤目标分钟 1")).toHaveValue("19");
      expect(screen.queryByLabelText("编辑通勤目标名称 3")).not.toBeInTheDocument();
    });
  });

  it("keeps the map focus action available before entering edit mode", async () => {
    renderWorkbenchApp();

    await waitForWorkbenchReady();

    fireEvent.click(screen.getByRole("button", { name: /项目二/ }));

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

  it("lets desktop edit mode promote an alias to the main project name", async () => {
    const { loadProjectEditContext, saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(loadProjectEditContext).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByRole("button", { name: "设为主名" })).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "选择别名“誉东苑”" })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "选择别名“誉东苑”" }));
    fireEvent.click(screen.getByRole("button", { name: "将“誉东苑”设为主名" }));

    expect(screen.getByLabelText("编辑项目名称")).toHaveValue("誉东苑");
    expect(
      within(screen.getByLabelText("项目详情")).getByText("项目二")
    ).toBeInTheDocument();

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          field_overrides: expect.objectContaining({
            display_name: "誉东苑",
            fang_alias: "海河府,项目二"
          })
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    await waitFor(() => {
      expect(
        within(screen.getByLabelText("项目结果列表")).getByRole("button", {
          name: /誉东苑/
        })
      ).toBeInTheDocument();
    });
  });

  it("shows the desktop boundary editing toolbar and keeps boundary draft changes local until save", async () => {
    await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().onBoundaryDraftChange).toBeTypeOf("function");
    });

    expect(screen.getByRole("button", { name: "新增范围块" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "编辑顶点" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "整体平移" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "删除project-2 原始范围" })
    ).toBeInTheDocument();

    await act(async () => {
      getLatestEditorState().onBoundaryDraftChange(
        {
          type: "MultiPolygon",
          coordinate_system: "gcj02",
          coordinates: [
            [
              [
                [117.295, 39.195],
                [117.305, 39.195],
                [117.305, 39.205],
                [117.295, 39.205],
                [117.295, 39.195]
              ]
            ],
            [
              [
                [117.296, 39.196],
                [117.306, 39.196],
                [117.306, 39.206],
                [117.296, 39.206],
                [117.296, 39.196]
              ]
            ]
          ]
        },
        {
          selectedBoundaryPartIndex: 1
        }
      );
    });

    await waitFor(() => {
      expect(
        screen.getByText("当前范围块 2 / 2。点击地图上的主范围切换块，点击候选范围可选中并删除。")
      ).toBeInTheDocument();
    });

    expect(screen.getByTestId("project-edit-save")).toBeInTheDocument();
  });

  it("lets Escape stop the active boundary tool during desktop edit mode", async () => {
    await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().enabled).toBe(true);
      expect(screen.getByRole("button", { name: "新增范围块" })).not.toBeDisabled();
    });

    fireEvent.click(screen.getByRole("button", { name: "新增范围块" }));

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "绘制中（按 Esc 结束）" })
      ).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "停止工具" })).toBeInTheDocument();
      expect(getLatestEditorState().boundaryToolMode).toBe("draw");
    });

    fireEvent.keyDown(window, {
      key: "Escape"
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "新增范围块" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "停止工具" })).not.toBeInTheDocument();
      expect(getLatestEditorState().boundaryToolMode).toBeNull();
    });
  });

  it("lets Escape stop translate mode during desktop boundary editing", async () => {
    await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().enabled).toBe(true);
      expect(screen.getByRole("button", { name: "整体平移" })).not.toBeDisabled();
    });

    fireEvent.click(screen.getByRole("button", { name: "整体平移" }));

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "平移中（按 Esc 结束）" })
      ).toBeInTheDocument();
      expect(getLatestEditorState().boundaryToolMode).toBe("translate");
    });

    fireEvent.keyDown(window, {
      key: "Escape"
    });

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "整体平移" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "停止工具" })).not.toBeInTheDocument();
      expect(getLatestEditorState().boundaryToolMode).toBeNull();
    });
  });

  it("deletes the selected local boundary part and updates the delete label", async () => {
    await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().onBoundaryDraftChange).toBeTypeOf("function");
    });

    await act(async () => {
      getLatestEditorState().onBoundaryDraftChange(
        {
          type: "MultiPolygon",
          coordinate_system: "gcj02",
          coordinates: [
            [
              [
                [117.295, 39.195],
                [117.305, 39.195],
                [117.305, 39.205],
                [117.295, 39.205],
                [117.295, 39.195]
              ]
            ],
            [
              [
                [117.296, 39.196],
                [117.306, 39.196],
                [117.306, 39.206],
                [117.296, 39.206],
                [117.296, 39.196]
              ]
            ]
          ]
        },
        {
          selectedBoundaryPartIndex: 1
        }
      );
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "删除当前范围块 2/2" })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "删除当前范围块 2/2" }));

    await waitFor(() => {
      expect(
        screen.getByText("当前范围块 1 / 1。点击地图上的主范围切换块，点击候选范围可选中并删除。")
      ).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: "删除当前范围块 1/1" })
      ).toBeInTheDocument();
    });
  });

  it("includes the local boundary draft in the unified save payload", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().onBoundaryDraftChange).toBeTypeOf("function");
    });

    await act(async () => {
      getLatestEditorState().onBoundaryDraftChange({
        type: "Polygon",
        coordinate_system: "gcj02",
        coordinates: [
          [
            [117.297, 39.197],
            [117.307, 39.197],
            [117.307, 39.207],
            [117.297, 39.207],
            [117.297, 39.197]
          ]
        ]
      });
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          boundary_draft: {
            type: "Polygon",
            coordinate_system: "gcj02",
            coordinates: [
              [
                [117.297, 39.197],
                [117.307, 39.197],
                [117.307, 39.207],
                [117.297, 39.207],
                [117.297, 39.197]
              ]
            ]
          }
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("includes a local multipolygon boundary draft in the unified save payload", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().onBoundaryDraftChange).toBeTypeOf("function");
    });

    await act(async () => {
      getLatestEditorState().onBoundaryDraftChange(
        {
          type: "MultiPolygon",
          coordinate_system: "gcj02",
          coordinates: [
            [
              [
                [117.297, 39.197],
                [117.307, 39.197],
                [117.307, 39.207],
                [117.297, 39.207],
                [117.297, 39.197]
              ]
            ],
            [
              [
                [117.308, 39.208],
                [117.318, 39.208],
                [117.318, 39.218],
                [117.308, 39.218],
                [117.308, 39.208]
              ]
            ]
          ]
        },
        {
          selectedBoundaryPartIndex: 1
        }
      );
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          boundary_draft: {
            type: "MultiPolygon",
            coordinate_system: "gcj02",
            coordinates: [
              [
                [
                  [117.297, 39.197],
                  [117.307, 39.197],
                  [117.307, 39.207],
                  [117.297, 39.207],
                  [117.297, 39.197]
                ]
              ],
              [
                [
                  [117.308, 39.208],
                  [117.318, 39.208],
                  [117.318, 39.218],
                  [117.308, 39.218],
                  [117.308, 39.208]
                ]
              ]
            ]
          }
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
  });

  it("sends clear_boundary_draft after deleting the last local boundary part", async () => {
    const { saveProjectEditSessionMutation } = await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().onBoundaryDraftChange).toBeTypeOf("function");
    });

    await act(async () => {
      getLatestEditorState().onBoundaryDraftChange({
        type: "Polygon",
        coordinate_system: "gcj02",
        coordinates: [
          [
            [117.297, 39.197],
            [117.307, 39.197],
            [117.307, 39.207],
            [117.297, 39.207],
            [117.297, 39.197]
          ]
        ]
      });
    });

    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: "删除当前范围块 1/1" })
      ).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "删除当前范围块 1/1" }));

    await waitFor(() => {
      expect(
        screen.getByText("当前还没有本地范围草稿。点击“新增范围块”后可直接在地图上绘制。")
      ).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(getLatestEditorState().boundary).toBeNull();
    });

    fireEvent.click(screen.getByTestId("project-edit-save"));

    await waitFor(() => {
      expect(saveProjectEditSessionMutation).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          clear_boundary_draft: true
        }),
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    const payload =
      saveProjectEditSessionMutation.mock.calls[
        saveProjectEditSessionMutation.mock.calls.length - 1
      ][1];
    expect(payload.boundary_draft).toBeUndefined();

    await waitFor(() => {
      expect(getLatestEditorState().boundary).toBeNull();
    });
  });

  it("exits edit mode when switching to a different project", async () => {
    const { loadProjectEditContext } = await openProjectEditor();

    await waitFor(() => {
      expect(loadProjectEditContext).toHaveBeenCalledTimes(1);
      expect(screen.getByRole("button", { name: "退出编辑" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /项目一/ }));

    await waitFor(() => {
      expect(
        within(screen.getByLabelText("项目详情")).getByRole("heading", {
          name: "项目一"
        })
      ).toBeInTheDocument();
      expect(screen.getByTestId("project-edit-toggle")).toBeInTheDocument();
      expect(screen.queryByTestId("project-edit-save")).not.toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "退出编辑" })).not.toBeInTheDocument();
    });

    expect(loadProjectEditContext).toHaveBeenCalledTimes(1);
  });

  it("supports Ctrl+Z undo for the current desktop edit draft", async () => {
    await openProjectEditor();

    await waitFor(() => {
      expect(getLatestEditorState().boundaryCandidates).toHaveLength(2);
    });

    await act(async () => {
      getLatestEditorState().onDeleteBoundaryCandidate("boundary-1");
    });

    await waitFor(() => {
      expect(getLatestEditorState().boundaryCandidates).toHaveLength(1);
      expect(getLatestEditorState().boundaryCandidates[0].candidate_id).toBe("boundary-2");
    });

    fireEvent.keyDown(window, {
      ctrlKey: true,
      key: "z"
    });

    await waitFor(() => {
      expect(getLatestEditorState().boundaryCandidates).toHaveLength(2);
      expect(getLatestEditorState().boundaryCandidates.map((item) => item.candidate_id)).toEqual([
        "boundary-1",
        "boundary-2"
      ]);
    });
  });
});

import {
  fireEvent,
  screen,
  waitFor,
  within
} from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  buildDecisionSceneDetailFixture,
  buildProjectDetailFixture,
  projectListItems
} from "./test/workbenchFixtures.js";
import {
  initializeDecisionSceneMap,
  renderWorkbenchApp,
  sceneMapController
} from "./test/workbenchHarness.jsx";
import { updateWorkbenchSessionState } from "./lib/workbenchSessionState.js";

function cloneValue(value) {
  return JSON.parse(JSON.stringify(value));
}

const OBJECTIVE_RULE_TEXTS = {
  "total-price":
    "取总价 P 与总面积 A；总价为区间时取下限，调整值 C=P+A×0.2。C<=240 为 9 分，240<C<=300 为 9-(C-240)/20，300<C<=320 为 6-(C-300)/6.67，320<C<=340 为 3-(C-320)/20，C>340 为 1 分。",
  "total-area":
    "取户型详情里的总面积 A；A<=70 为 3.5 分，70<A<=75 为 4.5 分，75<A<=80 为 5+0.2×(A-75)，80<A<=90 为 6+0.2×(A-80)，90<A<=100 为 8+0.03×(A-90)，100<A<=115 为 8.3，115<A<=130 为 8.1，A>130 为 7.8。",
  commute:
    "取天津站与天津西站中更近的通勤时间；20 分钟内 10 分，25 分钟内 9 分，30 分钟内 8 分，35 分钟内 7 分，40 分钟内 6 分，45 分钟内 5 分，50 分钟内 4 分，55 分钟内 3 分，60 分钟内 2 分，70 分钟内 1 分，以上 0 分。",
  inventory:
    "可售库存越高越好；120 套及以上 10 分，90 套及以上 9 分，70 套及以上 8 分，50 套及以上 7 分，35 套及以上 6 分，20 套及以上 5 分，10 套及以上 4 分，5 套及以上 3 分，2 套及以上 2 分，1 套及以上 1 分，0 套 0 分。",
  delivery:
    "目标交付窗口为 2027 年 1-6 月；2027-06-30 及以前统一 8 分，延期 3 个月内 7 分，6 个月内 6 分，12 个月内 5 分，18 个月内 4 分，24 个月内 3 分，30 个月内 2 分，36 个月内 1 分，更晚 0 分。"
};

function resolveProjectDetailByFloorplanId(floorplanId) {
  const details = [
    buildProjectDetailFixture("project-1"),
    buildProjectDetailFixture("project-2"),
    buildProjectDetailFixture("project-3")
  ];

  for (const detail of details) {
    const floorplan = (detail.media.floorplans || []).find(
      (item) => item.floorplan_id === floorplanId
    );
    if (floorplan) {
      return {
        floorplan,
        project: detail
      };
    }
  }

  return null;
}

function buildObjectiveScoreBlueprint(floorplanId) {
  switch (floorplanId) {
    case "project-2:floorplan:102":
      return {
        commute: { final_score: 9, raw_value: 25, raw_value_text: "天津站 25 分钟" },
        delivery: { final_score: 4, raw_value: 18, raw_value_text: "2028-12-31" },
        inventory: { final_score: 3, raw_value: 4, raw_value_text: "4 套" },
        "total-price": { final_score: 0, raw_value: null, raw_value_text: "310 万/套" }
      };
    case "project-2:floorplan:128":
      return {
        commute: { final_score: 9, raw_value: 25, raw_value_text: "天津站 25 分钟" },
        delivery: { final_score: 4, raw_value: 18, raw_value_text: "2028-12-31" },
        inventory: { final_score: 2, raw_value: 2, raw_value_text: "2 套" },
        "total-price": { final_score: 0, raw_value: null, raw_value_text: "418 万/套" }
      };
    default:
      return {
        commute: { final_score: 8, raw_value: 30, raw_value_text: "天津站 30 分钟" },
        delivery: { final_score: 4, raw_value: 18, raw_value_text: "2028-12-31" },
        inventory: { final_score: 1, raw_value: 1, raw_value_text: "1 套" },
        "total-area": { final_score: 8.2, raw_value: 96.8, raw_value_text: "96.8㎡" },
        "total-price": { final_score: 2.03, raw_value: 339.36, raw_value_text: "320 万/套" }
      };
  }
}

function buildSceneProjectContext(projectId) {
  const project = projectListItems.find((item) => item.project_id === projectId);
  if (!project) {
    return null;
  }

  return {
    display_name: project.display_name,
    district: project.district,
    finish_date: project.finish_date,
    finish_year: project.finish_year,
    latitude_gcj02: project.latitude_gcj02,
    longitude_gcj02: project.longitude_gcj02,
    metro_commute_minutes: project.metro_commute_minutes,
    price_total_text: project.price_total_text,
    project_id: project.project_id
  };
}

function recomputeScene(scene) {
  const nextScene = cloneValue(scene);
  const dimensionById = new Map(
    nextScene.dimensions.map((dimension) => [dimension.dimension_id, dimension])
  );

  nextScene.members = nextScene.members.map((member) => {
    const normalizedScores = member.scores.map((score) => {
      const dimension = dimensionById.get(score.dimension_id);
      return dimension
        ? {
            ...score,
            weight_percent: dimension.weight_percent
          }
        : score;
    });

    const weightedTotal = normalizedScores.reduce((total, score) => {
      const finalScore = Number(score.final_score ?? 0);
      const weight = Number(score.weight_percent ?? 0);
      return total + (finalScore * weight) / 100;
    }, 0);

    return {
      ...member,
      scores: normalizedScores,
      weighted_total: Number(weightedTotal.toFixed(2))
    };
  });

  nextScene.members.sort((left, right) => right.weighted_total - left.weighted_total);
  nextScene.members = nextScene.members.map((member, index) => ({
    ...member,
    rank: index + 1
  }));
  nextScene.member_count = nextScene.members.length;
  nextScene.ranking = nextScene.members.map((member) => ({
    rank: member.rank,
    floorplan_id: member.floorplan_id,
    project_id: member.project_id,
    project_display_name: member.project_display_name,
    floorplan_display_name: member.floorplan_display_name,
    layout_structure: member.layout_structure,
    weighted_total: member.weighted_total
  }));
  nextScene.represented_projects = [
    ...new Set(nextScene.members.map((member) => member.project_id))
  ]
    .map((projectId) => buildSceneProjectContext(projectId))
    .filter(Boolean);
  nextScene.candidate_projects = projectListItems
    .map((project) => buildSceneProjectContext(project.project_id))
    .filter(Boolean);

  return nextScene;
}

function buildSceneMember(scene, floorplanId) {
  const resolved = resolveProjectDetailByFloorplanId(floorplanId);
  if (!resolved) {
    throw new Error(`unknown floorplan: ${floorplanId}`);
  }

  const projectSummary = projectListItems.find(
    (project) => project.project_id === resolved.project.project_id
  );
  const objectiveBlueprint = buildObjectiveScoreBlueprint(floorplanId);

  return {
    floorplan_id: floorplanId,
    project_id: resolved.project.project_id,
    project_display_name: resolved.project.display_name,
    project_district: resolved.project.district,
    floorplan_display_name: resolved.floorplan.layout_name,
    layout_structure: resolved.floorplan.layout_structure,
    layout_area_sqm: null,
    price_total_effective_text: resolved.floorplan.price_total_effective_text,
    decision_tag: resolved.floorplan.decision_tag,
    metro_commute_minutes: projectSummary?.metro_commute_minutes ?? null,
    finish_date: projectSummary?.finish_date ?? null,
    finish_year: projectSummary?.finish_year ?? null,
    inventory_available_room_count:
      floorplanId === "project-2:floorplan:102"
        ? 4
        : floorplanId === "project-2:floorplan:128"
        ? 2
        : 1,
    rank: 0,
    weighted_total: 0,
    scores: scene.dimensions.map((dimension) => {
      const objectiveScore = objectiveBlueprint[dimension.dimension_key];
      if (dimension.dimension_kind === "objective") {
        return {
          dimension_id: dimension.dimension_id,
          dimension_key: dimension.dimension_key,
          label: dimension.label,
          dimension_kind: dimension.dimension_kind,
          score_scope: dimension.score_scope,
          weight_percent: dimension.weight_percent,
          raw_value: objectiveScore?.raw_value ?? null,
          raw_value_text: objectiveScore?.raw_value_text ?? null,
          scoring_rule_text: OBJECTIVE_RULE_TEXTS[dimension.dimension_key] || null,
          suggested_score: objectiveScore?.final_score ?? null,
          final_score: objectiveScore?.final_score ?? null,
          final_score_source: "rule",
          note: null
        };
      }

      return {
        dimension_id: dimension.dimension_id,
        dimension_key: dimension.dimension_key,
        label: dimension.label,
        dimension_kind: dimension.dimension_kind,
        score_scope: dimension.score_scope,
        weight_percent: dimension.weight_percent,
        raw_value: null,
        raw_value_text: null,
        scoring_rule_text: null,
        suggested_score: null,
        final_score: null,
        final_score_source: "unset",
        note: null
      };
    })
  };
}

function setMemberScore(member, dimensionKey, finalScore, note = null) {
  member.scores = member.scores.map((score) =>
    score.dimension_key === dimensionKey
      ? {
          ...score,
          final_score: finalScore,
          final_score_source: score.dimension_kind === "subjective" ? "scene" : "rule",
          note
        }
      : score
  );
  return member;
}

function setAllMemberScores(member, finalScore, note = null) {
  member.scores = member.scores.map((score) => ({
    ...score,
    final_score: finalScore,
    final_score_source: score.dimension_kind === "subjective" ? "scene" : "rule",
    note: score.dimension_kind === "subjective" ? note : score.note
  }));
  return member;
}

function buildLargeSceneFixture() {
  const sceneId = "decision-scene:demo-1";
  const scene = cloneValue(buildDecisionSceneDetailFixture(sceneId));
  scene.members = [
    setMemberScore(buildSceneMember(scene, "project-2:floorplan:89"), "layout-preference", 10, "首选"),
    buildSceneMember(scene, "project-2:floorplan:102"),
    buildSceneMember(scene, "project-2:floorplan:128"),
    buildSceneMember(scene, "project-1-floorplan-1"),
    setAllMemberScores(buildSceneMember(scene, "project-3-floorplan-1"), 0, "待复看")
  ];
  return recomputeScene(scene);
}

function createStatefulSceneApi(initialScenes = null) {
  const resolvedScenes =
    Array.isArray(initialScenes) && initialScenes.length > 0
      ? initialScenes.map((scene) => recomputeScene(cloneValue(scene)))
      : [recomputeScene(buildDecisionSceneDetailFixture())];
  const sceneStore = new Map(resolvedScenes.map((scene) => [scene.scene_id, scene]));

  function readScene(sceneId) {
    const scene = sceneStore.get(sceneId);
    if (!scene) {
      throw new Error(`scene not found: ${sceneId}`);
    }
    return cloneValue(scene);
  }

  function writeScene(scene) {
    const normalizedScene = recomputeScene({
      ...scene,
      updated_at: "2026-05-01T11:30:00Z"
    });
    sceneStore.set(normalizedScene.scene_id, normalizedScene);
    return cloneValue(normalizedScene);
  }

  return {
    scene: {
      addMembers: vi.fn(async (sceneId, payload) => {
        const scene = readScene(sceneId);
        (payload?.floorplan_ids || []).forEach((floorplanId) => {
          if (scene.members.some((member) => member.floorplan_id === floorplanId)) {
            return;
          }
          scene.members.push(buildSceneMember(scene, floorplanId));
        });
        return writeScene(scene);
      }),
      export: vi.fn(async (sceneId) => {
        const scene = readScene(sceneId);
        return {
          scene_id: sceneId,
          filename: `${scene.name}-export.md`,
          markdown: `# ${scene.name}\n\n## 场景备注\n\n${scene.notes.scene_note || ""}\n`
        };
      }),
      loadDeleteSummary: vi.fn(async (sceneId) => {
        const scene = readScene(sceneId);
        return {
          scene_id: scene.scene_id,
          name: scene.name,
          member_count: scene.member_count,
          updated_at: scene.updated_at,
          top_ranked_floorplans: scene.ranking.slice(0, 3)
        };
      }),
      loadDetail: vi.fn(async (sceneId) => readScene(sceneId)),
      loadList: vi.fn(async () => {
        const items = [...sceneStore.values()].map((scene) => ({
          scene_id: scene.scene_id,
          name: scene.name,
          member_count: scene.member_count,
          updated_at: scene.updated_at,
          top_ranked_floorplans: scene.ranking.slice(0, 3)
        }));
        return {
          total: items.length,
          items
        };
      }),
      removeMembers: vi.fn(async (sceneId, payload) => {
        const scene = readScene(sceneId);
        scene.members = scene.members.filter(
          (member) => !(payload?.floorplan_ids || []).includes(member.floorplan_id)
        );
        return writeScene(scene);
      }),
      updateNotes: vi.fn(async (sceneId, payload) => {
        const scene = readScene(sceneId);
        scene.notes = {
          ...scene.notes,
          ...(payload?.fields || {})
        };
        return writeScene(scene);
      }),
      updateScore: vi.fn(async (sceneId, payload) => {
        const scene = readScene(sceneId);
        const member = scene.members.find(
          (item) => item.floorplan_id === payload.floorplan_id
        );
        const score = member?.scores.find(
          (item) => item.dimension_id === payload.dimension_id
        );
        if (score) {
          score.final_score = payload.final_score;
          score.note = payload.note ?? null;
          score.final_score_source =
            payload.final_score === null || payload.final_score === undefined
              ? score.suggested_score === null || score.suggested_score === undefined
                ? "unset"
                : score.dimension_kind === "objective"
                ? "rule"
                : "scene"
              : "scene";
        }
        return writeScene(scene);
      }),
      updateWeights: vi.fn(async (sceneId, payload) => {
        const scene = readScene(sceneId);
        scene.dimensions = scene.dimensions.map((dimension) => {
          const update = (payload?.weights || []).find(
            (item) => item.dimension_id === dimension.dimension_id
          );
          return update
            ? {
                ...dimension,
                weight_percent: Number(update.weight_percent)
              }
            : dimension;
        });
        return writeScene(scene);
      })
    }
  };
}

async function openSceneWorkspace(options = {}) {
  window.sessionStorage.clear();
  window.localStorage.removeItem("tj-house.sceneTableOrientation.v1");
  const renderResult = renderWorkbenchApp(options);

  await waitFor(() => {
    expect(screen.getByRole("tab", { name: "决策" })).toBeInTheDocument();
  });

  fireEvent.click(screen.getByRole("tab", { name: "决策" }));
  return renderResult;
}

async function openFirstScene(options = {}) {
  const renderResult = await openSceneWorkspace(options);

  await waitFor(() => {
    expect(screen.getByRole("button", { name: /首轮对比/ })).toBeInTheDocument();
  });
  fireEvent.click(screen.getByRole("button", { name: /首轮对比/ }));

  await waitFor(() => {
    expect(screen.getByLabelText("决策场景工作区")).toBeInTheDocument();
    expect(screen.getByLabelText("决策场景名称")).toHaveValue("首轮对比");
  });

  return renderResult;
}

describe("decision scene workspace", () => {
  it("restores the scene workspace from session state and preserves browse filters when switching back", async () => {
    const sceneApi = createStatefulSceneApi();

    updateWorkbenchSessionState({
      activeSceneId: "decision-scene:demo-1",
      activeWorkspace: "scene",
      filters: {
        district: "all",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "河东区",
        saleStatus: "all"
      }
    });

    renderWorkbenchApp({
      api: sceneApi
    });

    await waitFor(() => {
      expect(sceneApi.scene.loadDetail).toHaveBeenCalledWith(
        "decision-scene:demo-1",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByLabelText("决策场景名称")).toHaveValue("首轮对比");
    });

    fireEvent.click(screen.getByRole("tab", { name: "项目" }));

    await waitFor(() => {
      expect(screen.getByLabelText("搜索项目或地图")).toHaveValue("河东区");
      expect(screen.getByText("2 / 3 个项目")).toBeInTheDocument();
    });
  });

  it("renders the decision scene as a unified table-first workbench", async () => {
    const sceneApi = createStatefulSceneApi();
    await openFirstScene({
      api: sceneApi
    });

    expect(screen.getByRole("table", { name: "户型比较矩阵" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "表格" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "地图" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "户型为列" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText("排序摘要")).not.toBeInTheDocument();
    expect(screen.queryByText("比较维度权重")).not.toBeInTheDocument();
    expect(screen.queryByText("位置对照")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "场景备注" })).not.toBeInTheDocument();
  });

  it("opens floorplan detail cards from both matrix orientations", async () => {
    const sceneApi = createStatefulSceneApi();
    const workbench = await openFirstScene({
      api: sceneApi
    });

    fireEvent.click(screen.getAllByRole("button", { name: /查看 .* 户型详情/ })[0]);

    await waitFor(() => {
      expect(workbench.loadProjectDetail).toHaveBeenCalledWith(
        "project-2",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });
    expect(await screen.findByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "关闭户型卡片" }));

    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: "户型详情卡片" })).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "户型为行" }));
    fireEvent.click(screen.getAllByRole("button", { name: /查看 .* 户型详情/ })[0]);

    expect(await screen.findByRole("dialog", { name: "户型详情卡片" })).toBeInTheDocument();
  });

  it("shows all members in one matrix and persists the orientation toggle locally", async () => {
    const sceneApi = createStatefulSceneApi([buildLargeSceneFixture()]);
    await openFirstScene({
      api: sceneApi
    });

    const matrix = screen.getByRole("table", { name: "户型比较矩阵" });
    expect(within(matrix).getByText("项目三")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "户型为行" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "户型为行" })).toHaveAttribute("aria-pressed", "true");
      expect(window.localStorage.getItem("tj-house.sceneTableOrientation.v1")).toBe("members-rows");
    });

    expect(screen.getByRole("spinbutton", { name: "总价 权重" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "总面积 权重" })).toBeInTheDocument();
    const rowMatrix = screen.getByRole("table", { name: "户型比较矩阵" });
    expect(within(rowMatrix).queryByText("3室2厅2卫")).not.toBeInTheDocument();
    expect(screen.queryByText("排序摘要")).not.toBeInTheDocument();

    const memberRows = [...rowMatrix.querySelectorAll("tbody tr")];
    const projectTwoTones = memberRows
      .filter((row) => row.textContent.includes("项目二"))
      .map((row) => [...row.classList].find((className) => className.includes("project-tone--")));
    expect(new Set(projectTwoTones).size).toBe(1);

    memberRows.slice(1).forEach((row, index) => {
      const previousRow = memberRows[index];
      const previousProject = ["项目一", "项目二", "项目三"].find((name) =>
        previousRow.textContent.includes(name)
      );
      const currentProject = ["项目一", "项目二", "项目三"].find((name) =>
        row.textContent.includes(name)
      );
      if (previousProject && currentProject && previousProject !== currentProject) {
        const previousTone = [...previousRow.classList].find((className) =>
          className.includes("project-tone--")
        );
        const currentTone = [...row.classList].find((className) =>
          className.includes("project-tone--")
        );
        expect(currentTone).not.toBe(previousTone);
      }
    });
  });

  it("edits one dimension weight without rebalancing the other dimensions", async () => {
    const balancedScene = buildLargeSceneFixture();
    balancedScene.dimensions = balancedScene.dimensions.map((dimension) =>
      dimension.dimension_key === "delivery"
        ? {
            ...dimension,
            weight_percent: 10
          }
        : dimension
    );
    const sceneApi = createStatefulSceneApi([balancedScene]);
    await openFirstScene({
      api: sceneApi
    });

    const totalPriceWeight = screen.getByRole("spinbutton", { name: "总价 权重" });
    const commuteWeight = screen.getByRole("spinbutton", { name: "通勤 权重" });
    const originalCommuteWeight = commuteWeight.value;

    fireEvent.change(totalPriceWeight, { target: { value: "19" } });

    await waitFor(() => {
      expect(totalPriceWeight).toHaveValue(19);
      expect(commuteWeight).toHaveValue(Number(originalCommuteWeight));
      expect(screen.getByText("101.00")).toHaveClass("is-error");
      expect(screen.getByRole("button", { name: "保存权重" })).toBeDisabled();
    });
    expect(sceneApi.scene.updateWeights).not.toHaveBeenCalled();
  });

  it("collapses the scene rail with the same handle pattern as project results", async () => {
    const sceneApi = createStatefulSceneApi();
    await openFirstScene({
      api: sceneApi
    });

    fireEvent.click(screen.getByRole("button", { name: "收起场景列表" }));

    await waitFor(() => {
      expect(screen.getByRole("button", { name: "展开场景列表" })).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: /首轮对比/ })).not.toBeInTheDocument();
    });
  });

  it("adds floorplans through the selector while preserving existing members", async () => {
    const sceneApi = createStatefulSceneApi();
    await openFirstScene({
      api: sceneApi
    });

    fireEvent.click(screen.getByRole("button", { name: "添加户型" }));

    const selector = await screen.findByRole("dialog", { name: "添加决策场景成员" });
    const selectorScope = within(selector);

    expect(selectorScope.getByText("项目二")).toBeInTheDocument();
    const candidateCheckbox = selectorScope.getByRole("checkbox", {
      name: /洋房102平/
    });
    fireEvent.click(candidateCheckbox);

    await waitFor(() => {
      expect(candidateCheckbox).toBeChecked();
      expect(selectorScope.getByText("待加入户型")).toBeInTheDocument();
    });

    fireEvent.click(selectorScope.getByRole("button", { name: "加入场景" }));

    await waitFor(() => {
      expect(sceneApi.scene.addMembers).toHaveBeenCalledWith(
        "decision-scene:demo-1",
        {
          floorplan_ids: ["project-2:floorplan:102"]
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(screen.getByText(/3 个户型/)).toBeInTheDocument();
    });
  });

  it("inherits project filters into the selector without mutating browse filters", async () => {
    window.sessionStorage.clear();
    window.localStorage.removeItem("tj-house.sceneTableOrientation.v1");
    updateWorkbenchSessionState({
      activeSceneId: "decision-scene:demo-1",
      activeWorkspace: "scene",
      filters: {
        decisionTag: "all",
        district: "河东区",
        finishYear: "all",
        priceUnitMax: "",
        priceUnitMin: "",
        searchQuery: "",
        saleStatus: "all"
      }
    });

    const sceneApi = createStatefulSceneApi();
    renderWorkbenchApp({
      api: sceneApi
    });

    await waitFor(() => {
      expect(screen.getByLabelText("决策场景名称")).toHaveValue("首轮对比");
    });

    fireEvent.click(screen.getByRole("button", { name: "添加户型" }));

    const selector = await screen.findByRole("dialog", { name: "添加决策场景成员" });
    const selectorScope = within(selector);

    await waitFor(() => {
      expect(selectorScope.getByLabelText("候选项目区域")).toHaveValue("河东区");
      expect(selectorScope.getByText("项目二")).toBeInTheDocument();
    });
    expect(selectorScope.queryByText("项目一")).not.toBeInTheDocument();

    fireEvent.change(selectorScope.getByLabelText("候选项目区域"), {
      target: {
        value: "南开区"
      }
    });

    await waitFor(() => {
      expect(selectorScope.getByText("项目一")).toBeInTheDocument();
    });
    expect(selectorScope.queryByText("项目二")).not.toBeInTheDocument();

    fireEvent.click(selectorScope.getByRole("button", { name: "关闭" }));
    fireEvent.click(screen.getByRole("tab", { name: "项目" }));

    await waitFor(() => {
      expect(screen.getByText("2 / 3 个项目")).toBeInTheDocument();
    });
  });

  it("reopens a project-scoped selector from a candidate marker on the scene map", async () => {
    const sceneApi = createStatefulSceneApi();
    const workbench = await openFirstScene({
      api: sceneApi
    });

    fireEvent.click(screen.getByRole("button", { name: "地图" }));

    await waitFor(() => {
      expect(initializeDecisionSceneMap).toHaveBeenCalledTimes(1);
      expect(sceneMapController.setProjectGroups).toHaveBeenCalled();
    });

    const latestProjectGroups =
      sceneMapController.setProjectGroups.mock.calls[
        sceneMapController.setProjectGroups.mock.calls.length - 1
      ][0];
    expect(latestProjectGroups.representedProjects.map((project) => project.project_id)).toEqual([
      "project-2",
      "project-1"
    ]);
    expect(latestProjectGroups.candidateProjects.map((project) => project.project_id)).toEqual([
      "project-1",
      "project-2",
      "project-3"
    ]);

    fireEvent.click(screen.getByRole("button", { name: "隐藏候选项目" }));

    await waitFor(() => {
      const hiddenProjectGroups =
        sceneMapController.setProjectGroups.mock.calls[
          sceneMapController.setProjectGroups.mock.calls.length - 1
        ][0];
      expect(hiddenProjectGroups.candidateProjects).toEqual([]);
    });
    expect(screen.getByRole("button", { name: "显示候选项目" })).toHaveAttribute(
      "aria-pressed",
      "false"
    );

    fireEvent.click(screen.getByRole("button", { name: "显示候选项目" }));

    await waitFor(() => {
      const restoredProjectGroups =
        sceneMapController.setProjectGroups.mock.calls[
          sceneMapController.setProjectGroups.mock.calls.length - 1
        ][0];
      expect(restoredProjectGroups.candidateProjects.map((project) => project.project_id)).toEqual([
        "project-1",
        "project-2",
        "project-3"
      ]);
    });

    initializeDecisionSceneMap.lastOnSelectProject({
      marker_state: "candidate",
      project_id: "project-3"
    });

    const selector = await screen.findByRole("dialog", { name: "添加决策场景成员" });
    const selectorScope = within(selector);

    await waitFor(() => {
      expect(workbench.loadProjectDetail).toHaveBeenCalledWith(
        "project-3",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    expect(selectorScope.getByText("项目三")).toBeInTheDocument();
    expect(selectorScope.queryByText("项目二")).not.toBeInTheDocument();
    expect(
      selectorScope.getByText("当前候选已收窄到单个项目。已经在场景内的户型会保留显示，但不能重复加入。")
    ).toBeInTheDocument();
  });

  it("persists scene notes and supports local undo redo", async () => {
    const sceneApi = createStatefulSceneApi();
    await openFirstScene({
      api: sceneApi,
      viewportWidth: 390
    });

    const conclusionField = screen.getByLabelText("场景备注");
    fireEvent.change(conclusionField, {
      target: {
        value: "项目二 89 平继续领先，但需要补一次噪音复看。"
      }
    });
    fireEvent.blur(conclusionField);

    await waitFor(() => {
      expect(sceneApi.scene.updateNotes).toHaveBeenCalledWith(
        "decision-scene:demo-1",
        {
          fields: {
            scene_note: "项目二 89 平继续领先，但需要补一次噪音复看。"
          }
        },
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "撤销" }));

    await waitFor(() => {
      expect(screen.getByLabelText("场景备注")).toHaveValue(
        "项目二 89 平暂时领先，项目一保留作价格锚点。\n\n我的判断：预算压着走，但希望通勤别太差。\n\n对象判断：更看重居住舒适度和交付确定性。"
      );
    });

    fireEvent.click(screen.getByRole("button", { name: "重做" }));

    await waitFor(() => {
      expect(screen.getByLabelText("场景备注")).toHaveValue(
        "项目二 89 平继续领先，但需要补一次噪音复看。"
      );
    });
  });

  it("exports the current scene through a browser download", async () => {
    const sceneApi = createStatefulSceneApi();
    const createObjectUrl = vi.fn(() => "blob:scene");
    const revokeObjectUrl = vi.fn();
    const anchorClick = vi.fn();
    const originalCreateObjectUrl = globalThis.URL.createObjectURL;
    const originalRevokeObjectUrl = globalThis.URL.revokeObjectURL;
    const originalCreateElement = document.createElement.bind(document);

    globalThis.URL.createObjectURL = createObjectUrl;
    globalThis.URL.revokeObjectURL = revokeObjectUrl;
    vi.spyOn(document, "createElement").mockImplementation((tagName) => {
      const element = originalCreateElement(tagName);
      if (tagName === "a") {
        element.click = anchorClick;
      }
      return element;
    });

    await openFirstScene({
      api: sceneApi
    });

    fireEvent.click(screen.getByRole("button", { name: "导出 Markdown" }));

    await waitFor(() => {
      expect(sceneApi.scene.export).toHaveBeenCalledWith(
        "decision-scene:demo-1",
        expect.objectContaining({
          env: expect.any(Object)
        })
      );
      expect(createObjectUrl).toHaveBeenCalledTimes(1);
      expect(anchorClick).toHaveBeenCalledTimes(1);
      expect(revokeObjectUrl).toHaveBeenCalledTimes(1);
    });

    document.createElement.mockRestore();
    globalThis.URL.createObjectURL = originalCreateObjectUrl;
    globalThis.URL.revokeObjectURL = originalRevokeObjectUrl;
  });
});

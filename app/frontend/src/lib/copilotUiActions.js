import { asError } from "./errors.js";
import { DEFAULT_PROJECT_FILTERS } from "./projectWorkbench.js";
import { EDIT_SCOPE_PROJECT } from "./workbenchEditScopes.js";

const COPILOT_PROJECT_DRAFT_FIELD_KEYS = new Set([
  "address",
  "area_range_text",
  "display_name",
  "district",
  "fang_alias",
  "finish_date",
  "house_type_text",
  "metro_commute_hub_code",
  "metro_commute_minutes",
  "metro_station_name",
  "metro_walking_distance_meters",
  "price_total_text",
  "price_unit_text",
  "sale_status"
]);
const COPILOT_SCENE_NOTE_FIELD_KEYS = new Set([
  "scene_note",
  "my_note",
  "partner_note",
  "shared_conclusion"
]);
const COPILOT_DECISION_TAG_KEYS = new Set(["follow", "important", "sprint"]);

function normalizeCopilotActionVersion(value) {
  if (value === null || value === undefined) {
    return null;
  }

  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

function buildIdlePoiSearchState() {
  return {
    activeQuery: "",
    error: null,
    loading: false,
    requestKey: 0,
    results: [],
    selectedResultId: null
  };
}

function pushActionError(ctx, errors, type, title, detail) {
  const errorPayload = { title, detail };
  ctx.setCopilotUiActionError?.(errorPayload);
  errors.push({ type, ...errorPayload });
}

function normalizeSceneId(value) {
  return String(value || "").trim() || null;
}

function normalizeFloorplanIdList(value) {
  if (!Array.isArray(value)) {
    return [];
  }
  return value
    .map((item) => String(item || "").trim())
    .filter(Boolean);
}

function resolveSceneTargetId(action, ctx, errors) {
  const explicitSceneId = normalizeSceneId(action?.scene_id);
  if (explicitSceneId) {
    return explicitSceneId;
  }

  if (ctx.activeWorkspace === "scene" && normalizeSceneId(ctx.activeSceneId)) {
    return normalizeSceneId(ctx.activeSceneId);
  }

  const type = String(action?.type || "").trim() || "scene_action";
  pushActionError(
    ctx,
    errors,
    type,
    "未打开决策场景",
    "当前没有打开的决策场景；请先打开场景，或在动作里显式提供 scene_id。"
  );
  return null;
}

export async function applyCopilotUiActions(payload, ctx) {
  const actionVersion = normalizeCopilotActionVersion(payload?.action_version);
  if (actionVersion !== null) {
    const lastVersion = ctx.lastCopilotActionVersionRef?.current;
    if (typeof lastVersion === "number" && actionVersion <= lastVersion) {
      return { ok: true, applied: [], errors: [], skipped: true };
    }
    if (ctx.lastCopilotActionVersionRef) {
      ctx.lastCopilotActionVersionRef.current = actionVersion;
    }
  }

  const actions = Array.isArray(payload?.actions) ? payload.actions : [];
  if (actions.length === 0) {
    return { ok: true, applied: [], errors: [], skipped: true };
  }

  let nextSelectedProjectId = ctx.selectedProjectId;
  let nextSelectedBuildingId = ctx.selectedBuildingId;
  let nextActiveWorkspace = ctx.activeWorkspace;
  let nextActiveSceneId = normalizeSceneId(ctx.activeSceneId);
  const applied = [];
  const errors = [];

  let hasProjectEditLease =
    Boolean(ctx.editLeaseStateRef?.current?.active) &&
    ctx.activeEditScopeRef?.current === EDIT_SCOPE_PROJECT;
  let leaseProjectId = hasProjectEditLease ? nextSelectedProjectId : null;

  for (const action of actions) {
    if (!action || typeof action !== "object") {
      continue;
    }

    const type = String(action.type || "").trim();
    if (!type) {
      continue;
    }

    if (type === "filters_set") {
      const mode = String(action.mode || "patch").trim();
      const filtersPayload =
        action.filters && typeof action.filters === "object" ? action.filters : null;
      if (!filtersPayload) {
        continue;
      }

      ctx.setPoiSearchState?.((currentValue) => {
        if (!currentValue?.activeQuery) {
          return currentValue;
        }
        return buildIdlePoiSearchState();
      });

      ctx.setFilters?.((current) => {
        const base = mode === "replace" ? DEFAULT_PROJECT_FILTERS : current;
        const nextValue = { ...base };
        for (const [key, value] of Object.entries(filtersPayload)) {
          if (!(key in DEFAULT_PROJECT_FILTERS)) {
            continue;
          }
          nextValue[key] = String(value);
        }
        return nextValue;
      });
      applied.push({ type });
      continue;
    }

    if (type === "filters_clear") {
      ctx.setPoiSearchState?.((currentValue) => {
        if (!currentValue?.activeQuery) {
          return currentValue;
        }
        return buildIdlePoiSearchState();
      });
      ctx.setFilters?.(DEFAULT_PROJECT_FILTERS);
      applied.push({ type });
      continue;
    }

    if (type === "project_select") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const projectId = String(action.project_id || "").trim();
      if (!projectId) {
        continue;
      }

      const targetProject =
        ctx.projects?.find((project) => project.project_id === projectId) ??
        ctx.projectDetailsById?.[projectId] ??
        null;
      if (!targetProject) {
        const errorPayload = {
          title: "未找到项目",
          detail: `无法选中未知项目：${projectId}`
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.handleSelectProject?.(targetProject);
      ctx.requestProjectDetailFocus?.();
      nextSelectedProjectId = projectId;
      nextSelectedBuildingId = null;
      applied.push({ type, project_id: projectId });
      continue;
    }

    if (type === "building_select") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const buildingId = String(action.building_id || "").trim();
      if (!buildingId) {
        continue;
      }

      const requestedProjectId = String(action.project_id || "").trim() || null;
      const effectiveProjectId = requestedProjectId || nextSelectedProjectId;

      if (!effectiveProjectId) {
        const errorPayload = {
          title: "未选择项目",
          detail: "请先选中一个项目再选择楼栋。"
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      if (effectiveProjectId !== nextSelectedProjectId) {
        const targetProject =
          ctx.projects?.find((project) => project.project_id === effectiveProjectId) ??
          ctx.projectDetailsById?.[effectiveProjectId] ??
          null;
        if (targetProject) {
          ctx.handleSelectProject?.(targetProject);
          ctx.requestProjectDetailFocus?.();
          nextSelectedProjectId = effectiveProjectId;
          nextSelectedBuildingId = null;
        } else {
          const errorPayload = {
            title: "未找到项目",
            detail: `无法在未知项目中选择楼栋：${effectiveProjectId}`
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.setSelectedBuildingId?.(buildingId);
      nextSelectedBuildingId = buildingId;
      if (ctx.isMobileViewport) {
        ctx.setMobileSheetMode?.("detail");
      }
      applied.push({ type, building_id: buildingId, project_id: effectiveProjectId });
      continue;
    }

    if (type === "floorplan_open") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const floorplanId = String(action.floorplan_id || "").trim();
      if (!floorplanId) {
        continue;
      }

      const requestedProjectId = String(action.project_id || "").trim() || null;
      const effectiveProjectId = requestedProjectId || nextSelectedProjectId;

      if (!effectiveProjectId) {
        const errorPayload = {
          title: "未选择项目",
          detail: "请先选中一个项目再打开户型。"
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      if (effectiveProjectId !== nextSelectedProjectId) {
        const targetProject =
          ctx.projects?.find((project) => project.project_id === effectiveProjectId) ??
          ctx.projectDetailsById?.[effectiveProjectId] ??
          null;
        if (targetProject) {
          ctx.setCopilotUiActionError?.(null);
          ctx.handleSelectProject?.(targetProject);
          ctx.requestProjectDetailFocus?.();
          nextSelectedProjectId = effectiveProjectId;
          nextSelectedBuildingId = null;
        } else {
          const errorPayload = {
            title: "未找到项目",
            detail: `无法在未知项目中打开户型：${effectiveProjectId}`
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.setFloorplanOpenRequest?.({
        projectId: effectiveProjectId,
        requestId: `copilot:${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        returnBuildingId: nextSelectedBuildingId,
        room: { floorplan_id: floorplanId }
      });
      if (ctx.isMobileViewport) {
        ctx.setMobileSheetMode?.("detail");
      }
      applied.push({ type, floorplan_id: floorplanId, project_id: effectiveProjectId });
      continue;
    }

    if (type === "mobile_set_mode") {
      const mode = String(action.mode || "").trim();
      if (!ctx.isMobileViewport) {
        continue;
      }
      if (mode !== "results" && mode !== "detail") {
        continue;
      }
      ctx.setMobileSheetMode?.(mode);
      applied.push({ type, mode });
      continue;
    }

    if (type === "project_edit_enter") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const projectId = String(action.project_id || "").trim();
      if (!projectId) {
        continue;
      }

      const targetProject =
        ctx.projects?.find((project) => project.project_id === projectId) ??
        ctx.projectDetailsById?.[projectId] ??
        null;
      if (!targetProject) {
        const errorPayload = {
          title: "未找到项目",
          detail: `无法进入未知项目的编辑模式：${projectId}`
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      ctx.setCopilotUiActionError?.(null);
      if (nextSelectedProjectId !== projectId) {
        ctx.handleSelectProject?.(targetProject);
        ctx.requestProjectDetailFocus?.();
        nextSelectedProjectId = projectId;
        nextSelectedBuildingId = null;
      }

      if (!hasProjectEditLease || leaseProjectId !== projectId) {
        const acquired = await ctx.acquireLeaseForScope?.(EDIT_SCOPE_PROJECT, projectId);
        if (!acquired) {
          const errorPayload = {
            title: "无法进入编辑模式",
            detail: "获取编辑锁失败，请稍后重试或手动进入编辑模式。"
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
        hasProjectEditLease = true;
        leaseProjectId = projectId;
      }

      ctx.setProjectEditMode?.(true);
      applied.push({ type, project_id: projectId });
      continue;
    }

    if (type === "project_draft_patch") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const projectId = String(action.project_id || "").trim();
      const patchFields =
        action.fields && typeof action.fields === "object" ? action.fields : null;
      if (!projectId || !patchFields) {
        continue;
      }

      if (nextSelectedProjectId !== projectId) {
        const targetProject =
          ctx.projects?.find((project) => project.project_id === projectId) ??
          ctx.projectDetailsById?.[projectId] ??
          null;
        if (targetProject) {
          ctx.setCopilotUiActionError?.(null);
          ctx.handleSelectProject?.(targetProject);
          ctx.requestProjectDetailFocus?.();
          nextSelectedProjectId = projectId;
          nextSelectedBuildingId = null;
        } else {
          const errorPayload = {
            title: "未找到项目",
            detail: `无法更新未知项目的草稿：${projectId}`
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
      }

      const unknownKeys = Object.keys(patchFields).filter(
        (key) => !COPILOT_PROJECT_DRAFT_FIELD_KEYS.has(key)
      );
      if (unknownKeys.length > 0) {
        const errorPayload = {
          title: "不支持的草稿字段",
          detail: `不支持字段：${unknownKeys.join(", ")}`
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      if (!hasProjectEditLease || leaseProjectId !== projectId) {
        const acquired = await ctx.acquireLeaseForScope?.(EDIT_SCOPE_PROJECT, projectId);
        if (!acquired) {
          const errorPayload = {
            title: "无法进入编辑模式",
            detail: "获取编辑锁失败，请稍后重试或手动进入编辑模式。"
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
        hasProjectEditLease = true;
        leaseProjectId = projectId;
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.setProjectEditMode?.(true);

      try {
        await ctx.waitForProjectEditDraftReady?.(projectId);
      } catch (error) {
        const nextError = asError(error);
        const errorPayload = {
          title: "草稿加载失败",
          detail: nextError.message
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      ctx.updateProjectEditDraft?.((current) => {
        if (!current) {
          return current;
        }

        const nextFields = { ...(current.fields || {}) };
        let changed = false;
        for (const [key, value] of Object.entries(patchFields)) {
          const normalizedValue = value === null || value === undefined ? "" : String(value);
          if (nextFields[key] !== normalizedValue) {
            nextFields[key] = normalizedValue;
            changed = true;
          }
        }

        if (!changed) {
          return current;
        }

        return {
          ...current,
          fields: nextFields
        };
      });
      applied.push({ type, project_id: projectId, fields: patchFields });
      continue;
    }

    if (type === "project_draft_point_set") {
      ctx.setActiveWorkspace?.("browse");
      nextActiveWorkspace = "browse";
      const projectId = String(action.project_id || "").trim();
      const longitude = Number(action.longitude_gcj02);
      const latitude = Number(action.latitude_gcj02);
      if (!projectId || !Number.isFinite(longitude) || !Number.isFinite(latitude)) {
        continue;
      }

      if (nextSelectedProjectId !== projectId) {
        const targetProject =
          ctx.projects?.find((project) => project.project_id === projectId) ??
          ctx.projectDetailsById?.[projectId] ??
          null;
        if (targetProject) {
          ctx.setCopilotUiActionError?.(null);
          ctx.handleSelectProject?.(targetProject);
          ctx.requestProjectDetailFocus?.();
          nextSelectedProjectId = projectId;
          nextSelectedBuildingId = null;
        } else {
          const errorPayload = {
            title: "未找到项目",
            detail: `无法更新未知项目的坐标草稿：${projectId}`
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
      }

      if (!hasProjectEditLease || leaseProjectId !== projectId) {
        const acquired = await ctx.acquireLeaseForScope?.(EDIT_SCOPE_PROJECT, projectId);
        if (!acquired) {
          const errorPayload = {
            title: "无法进入编辑模式",
            detail: "获取编辑锁失败，请稍后重试或手动进入编辑模式。"
          };
          ctx.setCopilotUiActionError?.(errorPayload);
          errors.push({ type, ...errorPayload });
          continue;
        }
        hasProjectEditLease = true;
        leaseProjectId = projectId;
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.setProjectEditMode?.(true);

      try {
        await ctx.waitForProjectEditDraftReady?.(projectId);
      } catch (error) {
        const nextError = asError(error);
        const errorPayload = {
          title: "草稿加载失败",
          detail: nextError.message
        };
        ctx.setCopilotUiActionError?.(errorPayload);
        errors.push({ type, ...errorPayload });
        continue;
      }

      ctx.handleEditDraftPointChange?.({
        longitude_gcj02: longitude,
        latitude_gcj02: latitude
      });
      applied.push({
        type,
        project_id: projectId,
        longitude_gcj02: longitude,
        latitude_gcj02: latitude
      });
      continue;
    }

    if (type === "scene_open") {
      const sceneId = normalizeSceneId(action.scene_id);
      if (!sceneId) {
        continue;
      }

      ctx.setCopilotUiActionError?.(null);
      ctx.syncSceneWorkspace?.({
        open: true,
        sceneId
      });
      nextActiveWorkspace = "scene";
      nextActiveSceneId = sceneId;
      applied.push({ type, scene_id: sceneId });
      continue;
    }

    if (type === "scene_create") {
      const sceneName = String(action.name || "").trim();
      if (!sceneName) {
        continue;
      }

      try {
        const scene = await ctx.createDecisionSceneMutation?.(
          { name: sceneName },
          { env: ctx.env }
        );
        if (!scene?.scene_id) {
          pushActionError(ctx, errors, type, "创建场景失败", "创建场景接口未返回有效 scene_id。");
          continue;
        }
        ctx.setCopilotUiActionError?.(null);
        ctx.syncSceneWorkspace?.({
          open: true,
          scene
        });
        nextActiveWorkspace = "scene";
        nextActiveSceneId = scene.scene_id;
        applied.push({
          type,
          scene_id: scene.scene_id,
          scene_name: scene.name || sceneName
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "创建场景失败", nextError.message);
      }
      continue;
    }

    if (type === "scene_member_add" || type === "scene_member_remove") {
      const sceneId = resolveSceneTargetId(
        action,
        {
          ...ctx,
          activeSceneId: nextActiveSceneId,
          activeWorkspace: nextActiveWorkspace
        },
        errors
      );
      if (!sceneId) {
        continue;
      }

      const floorplanIds = normalizeFloorplanIdList(action.floorplan_ids);
      if (floorplanIds.length === 0) {
        continue;
      }

      try {
        const mutation = type === "scene_member_add"
          ? ctx.addDecisionSceneMembersMutation
          : ctx.removeDecisionSceneMembersMutation;
        const scene = await mutation?.(
          sceneId,
          { floorplan_ids: floorplanIds },
          { env: ctx.env }
        );
        ctx.setCopilotUiActionError?.(null);
        ctx.syncSceneWorkspace?.({ sceneId, scene });
        applied.push({
          type,
          scene_id: sceneId,
          floorplan_ids: floorplanIds
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(
          ctx,
          errors,
          type,
          type === "scene_member_add" ? "添加场景成员失败" : "移除场景成员失败",
          nextError.message
        );
      }
      continue;
    }

    if (type === "scene_weight_update") {
      const sceneId = resolveSceneTargetId(
        action,
        {
          ...ctx,
          activeSceneId: nextActiveSceneId,
          activeWorkspace: nextActiveWorkspace
        },
        errors
      );
      if (!sceneId) {
        continue;
      }

      const weights = Array.isArray(action.weights)
        ? action.weights
            .map((item) => {
              if (!item || typeof item !== "object") {
                return null;
              }
              const dimensionKey = String(item.dimension_key || "").trim();
              const weightPercent = Number(item.weight_percent);
              if (!dimensionKey || !Number.isFinite(weightPercent)) {
                return null;
              }
              return {
                dimension_key: dimensionKey,
                weight_percent: weightPercent
              };
            })
            .filter(Boolean)
        : [];
      if (weights.length === 0) {
        continue;
      }

      try {
        const scene = await ctx.updateDecisionSceneWeightsMutation?.(
          sceneId,
          { weights },
          { env: ctx.env }
        );
        ctx.setCopilotUiActionError?.(null);
        ctx.syncSceneWorkspace?.({ sceneId, scene });
        applied.push({ type, scene_id: sceneId, weights });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "更新场景权重失败", nextError.message);
      }
      continue;
    }

    if (type === "scene_score_update") {
      const sceneId = resolveSceneTargetId(
        action,
        {
          ...ctx,
          activeSceneId: nextActiveSceneId,
          activeWorkspace: nextActiveWorkspace
        },
        errors
      );
      if (!sceneId) {
        continue;
      }

      const floorplanId = String(action.floorplan_id || "").trim();
      const dimensionKey = String(action.dimension_key || "").trim();
      const scoreScope = String(action.score_scope || "").trim();
      const rawFinalScore = action.final_score;
      const finalScore =
        rawFinalScore === null || rawFinalScore === undefined || rawFinalScore === ""
          ? null
          : Number(rawFinalScore);
      const note =
        action.note === null || action.note === undefined ? null : String(action.note);
      if (
        !floorplanId ||
        !dimensionKey ||
        (scoreScope !== "global" && scoreScope !== "scene") ||
        (finalScore !== null &&
          (!Number.isFinite(finalScore) || !Number.isInteger(finalScore)))
      ) {
        continue;
      }

      try {
        const scene = await ctx.updateDecisionSceneScoreMutation?.(
          sceneId,
          {
            dimension_key: dimensionKey,
            final_score: finalScore,
            floorplan_id: floorplanId,
            note,
            score_scope: scoreScope
          },
          { env: ctx.env }
        );
        ctx.setCopilotUiActionError?.(null);
        ctx.syncSceneWorkspace?.({ sceneId, scene });
        applied.push({
          type,
          scene_id: sceneId,
          floorplan_id: floorplanId,
          dimension_key: dimensionKey,
          score_scope: scoreScope,
          final_score: finalScore,
          note
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "更新场景评分失败", nextError.message);
      }
      continue;
    }

    if (type === "scene_notes_update") {
      const sceneId = resolveSceneTargetId(
        action,
        {
          ...ctx,
          activeSceneId: nextActiveSceneId,
          activeWorkspace: nextActiveWorkspace
        },
        errors
      );
      if (!sceneId) {
        continue;
      }

      const rawFields = action.fields && typeof action.fields === "object" ? action.fields : null;
      if (!rawFields) {
        continue;
      }
      const unknownKeys = Object.keys(rawFields).filter(
        (key) => !COPILOT_SCENE_NOTE_FIELD_KEYS.has(key)
      );
      if (unknownKeys.length > 0) {
        pushActionError(
          ctx,
          errors,
          type,
          "不支持的场景备注字段",
          `不支持字段：${unknownKeys.join(", ")}`
        );
        continue;
      }

      try {
        const scene = await ctx.updateDecisionSceneNotesMutation?.(
          sceneId,
          {
            fields: Object.fromEntries(
              Object.entries(rawFields).map(([key, value]) => [
                key,
                value === null || value === undefined ? null : String(value)
              ])
            )
          },
          { env: ctx.env }
        );
        ctx.setCopilotUiActionError?.(null);
        ctx.syncSceneWorkspace?.({ sceneId, scene });
        applied.push({
          type,
          scene_id: sceneId,
          fields: rawFields
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "更新场景备注失败", nextError.message);
      }
      continue;
    }

    if (type === "scene_export") {
      const sceneId = resolveSceneTargetId(
        action,
        {
          ...ctx,
          activeSceneId: nextActiveSceneId,
          activeWorkspace: nextActiveWorkspace
        },
        errors
      );
      if (!sceneId) {
        continue;
      }

      try {
        const exportPayload = await ctx.exportDecisionSceneMutation?.(sceneId, {
          env: ctx.env
        });
        if (exportPayload?.filename && typeof exportPayload?.markdown === "string") {
          ctx.downloadMarkdown?.(exportPayload.filename, exportPayload.markdown);
        }
        ctx.setCopilotUiActionError?.(null);
        applied.push({
          type,
          scene_id: sceneId,
          filename: exportPayload?.filename || null
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "导出场景失败", nextError.message);
      }
      continue;
    }

    if (type === "floorplan_decision_tag_update") {
      const projectId = String(action.project_id || "").trim();
      const floorplanId = String(action.floorplan_id || "").trim();
      const rawDecisionTag = action.decision_tag;
      const decisionTag =
        rawDecisionTag === null || rawDecisionTag === undefined || rawDecisionTag === ""
          ? null
          : String(rawDecisionTag).trim();
      if (!projectId || !floorplanId) {
        continue;
      }
      if (decisionTag !== null && !COPILOT_DECISION_TAG_KEYS.has(decisionTag)) {
        pushActionError(
          ctx,
          errors,
          type,
          "不支持的户型标签",
          `不支持标签：${decisionTag}`
        );
        continue;
      }

      try {
        const mutationResult = await ctx.updateProjectFloorplanDecisionTagMutation?.(
          projectId,
          floorplanId,
          {
            decision_tag: decisionTag
          },
          {
            env: ctx.env
          }
        );
        ctx.applyReturnedFloorplanDecisionTagMutationResult?.(
          projectId,
          floorplanId,
          mutationResult
        );

        const activeSceneId = normalizeSceneId(ctx.activeSceneId);
        if (
          ctx.activeWorkspace === "scene" &&
          activeSceneId &&
          typeof ctx.loadDecisionSceneDetail === "function"
        ) {
          try {
            const refreshedScene = await ctx.loadDecisionSceneDetail(activeSceneId, {
              candidateProjectIds: ctx.browseCandidateProjectIds,
              env: ctx.env
            });
            ctx.syncSceneWorkspace?.({
              sceneId: activeSceneId,
              scene: refreshedScene
            });
          } catch (error) {
            // Keep the tag mutation applied even if the scene refresh lags behind.
          }
        }

        ctx.setCopilotUiActionError?.(null);
        applied.push({
          type,
          project_id: projectId,
          floorplan_id: floorplanId,
          decision_tag: decisionTag
        });
      } catch (error) {
        const nextError = asError(error);
        pushActionError(ctx, errors, type, "更新户型标签失败", nextError.message);
      }
      continue;
    }

    const errorPayload = {
      title: "不支持的动作",
      detail: `暂不支持动作类型：${type}`
    };
    ctx.setCopilotUiActionError?.(errorPayload);
    errors.push({ type, ...errorPayload });
  }

  return { ok: errors.length === 0, applied, errors };
}

import { readProjectApiConfig } from "./projectApiConfig.js";

export const EDIT_LEASE_TOKEN_HEADER = "X-TJ-House-Lease-Token";
export const EXPECTED_REVISION_HEADER = "X-TJ-House-Expected-Revision";

function buildProtectedHeaders({ expectedRevision, leaseToken } = {}) {
  const headers = {};
  if (leaseToken) {
    headers[EDIT_LEASE_TOKEN_HEADER] = String(leaseToken);
  }
  if (expectedRevision !== null && expectedRevision !== undefined) {
    headers[EXPECTED_REVISION_HEADER] = String(expectedRevision);
  }
  return headers;
}

async function readJsonResponse(response, fallbackMessage) {
  const responseText = await response.text();
  let payload = null;

  if (responseText) {
    try {
      payload = JSON.parse(responseText);
    } catch (error) {
      throw new Error(fallbackMessage);
    }
  }

  if (!response.ok) {
    const detail =
      payload && typeof payload.detail === "string" ? payload.detail : fallbackMessage;
    const error = new Error(detail);
    error.payload = payload;
    error.status = response.status;
    throw error;
  }

  return payload;
}

function resolveMaybeRelativeUrl(baseUrl, value) {
  if (typeof value !== "string" || value.length === 0) {
    return value ?? null;
  }

  let resolutionBaseUrl = `${baseUrl}/`;
  if (baseUrl.startsWith("/")) {
    const runtimeOrigin =
      typeof window !== "undefined" && typeof window.location?.origin === "string"
        ? window.location.origin
        : null;
    resolutionBaseUrl = runtimeOrigin ? `${runtimeOrigin}${baseUrl}/` : "http://localhost/";
  }

  try {
    return new URL(value, resolutionBaseUrl).toString();
  } catch (error) {
    return value;
  }
}

function appendMediaVersion(urlValue, versionToken) {
  if (typeof urlValue !== "string" || urlValue.length === 0) {
    return urlValue ?? null;
  }
  if (typeof versionToken !== "string" || versionToken.length === 0) {
    return urlValue;
  }

  try {
    const url = new URL(urlValue);
    if (!url.pathname.startsWith("/media/")) {
      return urlValue;
    }
    url.searchParams.set("v", versionToken);
    return url.toString();
  } catch (error) {
    return urlValue;
  }
}

function buildFloorplanMediaVersion(item) {
  if (!item || typeof item !== "object") {
    return null;
  }

  return (
    item.floorplan_id ||
    item.image_id ||
    item.photo_id ||
    item.media_relative_path ||
    item.media_file_name ||
    null
  );
}

function hydrateMediaUrls(baseUrl, mediaItems) {
  if (!Array.isArray(mediaItems)) {
    return [];
  }

  return mediaItems.map((item) => {
    if (!item || typeof item !== "object") {
      return item;
    }

    const mediaVersion = buildFloorplanMediaVersion(item);
    const reviewMediaVersion = item.floorplan_id
      ? `${item.floorplan_id}:review`
      : mediaVersion;

    return {
      ...item,
      local_media_url: appendMediaVersion(
        resolveMaybeRelativeUrl(baseUrl, item.local_media_url),
        mediaVersion
      ),
      media_url: appendMediaVersion(
        resolveMaybeRelativeUrl(baseUrl, item.media_url),
        mediaVersion
      ),
      detail_media_url: appendMediaVersion(
        resolveMaybeRelativeUrl(baseUrl, item.detail_media_url),
        reviewMediaVersion
      ),
      image_items: Array.isArray(item.image_items)
        ? item.image_items.map((imageItem) => ({
            ...imageItem,
            local_media_url: appendMediaVersion(
              resolveMaybeRelativeUrl(baseUrl, imageItem?.local_media_url),
              buildFloorplanMediaVersion(imageItem)
            ),
            media_url: appendMediaVersion(
              resolveMaybeRelativeUrl(baseUrl, imageItem?.media_url),
              buildFloorplanMediaVersion(imageItem)
            )
          }))
        : item.image_items,
      photos: Array.isArray(item.photos)
        ? item.photos.map((photoItem) => ({
            ...photoItem,
            local_media_url: appendMediaVersion(
              resolveMaybeRelativeUrl(baseUrl, photoItem?.local_media_url),
              buildFloorplanMediaVersion(photoItem)
            ),
            media_url: appendMediaVersion(
              resolveMaybeRelativeUrl(baseUrl, photoItem?.media_url),
              buildFloorplanMediaVersion(photoItem)
            )
          }))
        : item.photos
    };
  });
}

function hydrateProjectDetailMedia(baseUrl, payload) {
  if (!payload || typeof payload !== "object") {
    return payload;
  }

  const media = payload.media;
  if (!media || typeof media !== "object") {
    return payload;
  }

  return {
    ...payload,
    media: {
      ...media,
      floorplans: hydrateMediaUrls(baseUrl, media.floorplans),
      photos: hydrateMediaUrls(baseUrl, media.photos)
    }
  };
}

function ensureProjectId(projectId, actionLabel) {
  if (!projectId) {
    throw new Error(`缺少 project_id，无法${actionLabel}。`);
  }
}

function ensureSceneId(sceneId, actionLabel) {
  if (!sceneId) {
    throw new Error(`缺少 scene_id，无法${actionLabel}。`);
  }
}

function ensureFetchImpl(fetchImpl, actionLabel) {
  if (typeof fetchImpl !== "function") {
    throw new Error(`当前环境不支持 fetch，无法${actionLabel}。`);
  }
}

function buildDecisionSceneDetailPath(sceneId, candidateProjectIds) {
  const normalizedIds = Array.isArray(candidateProjectIds)
    ? candidateProjectIds
        .map((projectId) => String(projectId || "").trim())
        .filter((projectId) => projectId.length > 0)
    : [];
  if (normalizedIds.length === 0) {
    return `/decision-scenes/${encodeURIComponent(sceneId)}`;
  }

  const searchParams = new URLSearchParams();
  normalizedIds.forEach((projectId) => {
    searchParams.append("candidate_project_ids", projectId);
  });
  return `/decision-scenes/${encodeURIComponent(sceneId)}?${searchParams.toString()}`;
}

async function requestApi({
  body = null,
  env = import.meta.env,
  fallbackMessage,
  formData = null,
  fetchImpl = globalThis.fetch,
  headers = null,
  method = "GET",
  path,
  requestLabel = "请求接口"
}) {
  ensureFetchImpl(fetchImpl, requestLabel);

  const { baseUrl } = readProjectApiConfig(env);
  const requestHeaders = formData !== null ? { ...(headers || {}) } : {
    ...(body ? { "Content-Type": "application/json" } : {}),
    ...(headers || {})
  };
  const response = await fetchImpl(`${baseUrl}${path}`, {
    body: formData ?? (body ? JSON.stringify(body) : undefined),
    headers: Object.keys(requestHeaders).length > 0 ? requestHeaders : undefined,
    method
  });

  const payload = await readJsonResponse(response, fallbackMessage);
  return {
    baseUrl,
    payload
  };
}

export async function fetchProjectList({
  env = import.meta.env,
  fetchImpl = globalThis.fetch
} = {}) {
  ensureFetchImpl(fetchImpl, "读取项目列表");

  const { baseUrl } = readProjectApiConfig(env);
  const response = await fetchImpl(`${baseUrl}/projects`);
  const payload = await readJsonResponse(response, "读取项目列表失败。");

  if (!payload || !Array.isArray(payload.items)) {
    throw new Error("项目列表响应格式无效。");
  }

  return payload.items;
}

export async function fetchDecisionSceneList({
  env = import.meta.env,
  fetchImpl = globalThis.fetch
} = {}) {
  const { payload } = await requestApi({
    env,
    fallbackMessage: "读取决策场景列表失败。",
    fetchImpl,
    path: "/decision-scenes",
    requestLabel: "读取决策场景列表"
  });

  if (!payload || !Array.isArray(payload.items)) {
    throw new Error("决策场景列表响应格式无效。");
  }

  return payload;
}

export async function createDecisionScene(payload, options = {}) {
  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "创建决策场景失败。",
    method: "POST",
    path: "/decision-scenes",
    requestLabel: "创建决策场景"
  });
  return responsePayload;
}

export async function fetchDecisionSceneDetail(sceneId, options = {}) {
  ensureSceneId(sceneId, "读取决策场景");
  const { candidateProjectIds, ...requestOptions } = options;

  const { payload } = await requestApi({
    ...requestOptions,
    fallbackMessage: "读取决策场景失败。",
    path: buildDecisionSceneDetailPath(sceneId, candidateProjectIds),
    requestLabel: "读取决策场景"
  });
  return payload;
}

export async function fetchDecisionSceneDeleteSummary(sceneId, options = {}) {
  ensureSceneId(sceneId, "读取决策场景删除摘要");

  const { payload } = await requestApi({
    ...options,
    fallbackMessage: "读取决策场景删除摘要失败。",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/delete-summary`,
    requestLabel: "读取决策场景删除摘要"
  });
  return payload;
}

export async function renameDecisionScene(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "重命名决策场景");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "重命名决策场景失败。",
    method: "PUT",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}`,
    requestLabel: "重命名决策场景"
  });
  return responsePayload;
}

export async function copyDecisionScene(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "复制决策场景");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "复制决策场景失败。",
    method: "POST",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/copy`,
    requestLabel: "复制决策场景"
  });
  return responsePayload;
}

export async function deleteDecisionScene(sceneId, options = {}) {
  ensureSceneId(sceneId, "删除决策场景");

  await requestApi({
    ...options,
    fallbackMessage: "删除决策场景失败。",
    method: "DELETE",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}`,
    requestLabel: "删除决策场景"
  });
}

export async function addDecisionSceneMembers(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "添加决策场景成员");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "添加决策场景成员失败。",
    method: "POST",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/members`,
    requestLabel: "添加决策场景成员"
  });
  return responsePayload;
}

export async function removeDecisionSceneMembers(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "移除决策场景成员");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "移除决策场景成员失败。",
    method: "POST",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/members/remove`,
    requestLabel: "移除决策场景成员"
  });
  return responsePayload;
}

export async function updateDecisionSceneWeights(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "更新决策场景权重");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新决策场景权重失败。",
    method: "PUT",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/weights`,
    requestLabel: "更新决策场景权重"
  });
  return responsePayload;
}

export async function updateDecisionSceneScore(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "更新决策场景评分");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新决策场景评分失败。",
    method: "PUT",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/scores`,
    requestLabel: "更新决策场景评分"
  });
  return responsePayload;
}

export async function updateDecisionSceneNotes(sceneId, payload, options = {}) {
  ensureSceneId(sceneId, "更新决策场景备注");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新决策场景备注失败。",
    method: "PUT",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/notes`,
    requestLabel: "更新决策场景备注"
  });
  return responsePayload;
}

export async function exportDecisionScene(sceneId, options = {}) {
  ensureSceneId(sceneId, "导出决策场景");

  const { payload } = await requestApi({
    ...options,
    fallbackMessage: "导出决策场景失败。",
    path: `/decision-scenes/${encodeURIComponent(sceneId)}/export`,
    requestLabel: "导出决策场景"
  });
  return payload;
}

export async function fetchProjectDetail(projectId, {
  env = import.meta.env,
  fetchImpl = globalThis.fetch
} = {}) {
  ensureProjectId(projectId, "读取项目详情");
  ensureFetchImpl(fetchImpl, "读取项目详情");

  const { baseUrl } = readProjectApiConfig(env);
  const response = await fetchImpl(
    `${baseUrl}/projects/${encodeURIComponent(projectId)}`
  );

  const payload = await readJsonResponse(response, "读取项目详情失败。");
  return hydrateProjectDetailMedia(baseUrl, payload);
}

export async function fetchProjectEditContext(projectId, options = {}) {
  ensureProjectId(projectId, "读取项目点位编辑上下文");

  const { payload } = await requestApi({
    ...options,
    fallbackMessage: "读取项目点位编辑上下文失败。",
    path: `/projects/${encodeURIComponent(projectId)}/edit-context`,
    requestLabel: "读取项目点位编辑上下文"
  });
  return payload;
}

export async function fetchEditLeaseStatus(options = {}) {
  const { payload } = await requestApi({
    ...options,
    fallbackMessage: "读取编辑锁状态失败。",
    path: "/edit-lease",
    requestLabel: "读取编辑锁状态"
  });
  return payload;
}

export async function acquireEditLease(payload, options = {}) {
  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "进入编辑模式失败。",
    method: "POST",
    path: "/edit-lease/acquire",
    requestLabel: "获取编辑锁"
  });
  return responsePayload;
}

export async function renewEditLease(payload, options = {}) {
  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "续租编辑锁失败。",
    method: "POST",
    path: "/edit-lease/renew",
    requestLabel: "续租编辑锁"
  });
  return responsePayload;
}

export async function releaseEditLease(payload, options = {}) {
  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "释放编辑锁失败。",
    method: "POST",
    path: "/edit-lease/release",
    requestLabel: "释放编辑锁"
  });
  return responsePayload;
}

export async function createProject(payload, options = {}) {
  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "创建小区失败。",
    headers: buildProtectedHeaders(options),
    method: "POST",
    path: "/projects",
    requestLabel: "创建小区"
  });
  return responsePayload;
}

export async function saveProjectEditSession(projectId, payload, options = {}) {
  ensureProjectId(projectId, "保存项目编辑会话");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "保存项目编辑会话失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/edit-session`,
    requestLabel: "保存项目编辑会话"
  });
  return responsePayload;
}

export async function saveProjectBuildingSalesEditSession(
  projectId,
  payload,
  options = {}
) {
  ensureProjectId(projectId, "保存楼栋销售编辑会话");

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "保存楼栋销售编辑会话失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/building-sales/edit-session`,
    requestLabel: "保存楼栋销售编辑会话"
  });
  return hydrateProjectDetailMedia(baseUrl, responsePayload);
}

function hydrateFloorplanWriteResponse(baseUrl, payload) {
  if (!payload || typeof payload !== "object") {
    return payload;
  }

  return hydrateMediaUrls(baseUrl, [payload])[0];
}

function buildUploadFormData(fields, file) {
  const formData = new FormData();
  Object.entries(fields || {}).forEach(([key, value]) => {
    if (value === null || value === undefined || value === "") {
      return;
    }
    formData.append(key, value);
  });
  formData.append("file", file);
  return formData;
}

export async function createProjectFloorplan(projectId, payload, options = {}) {
  ensureProjectId(projectId, "新建户型");

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "新建户型失败。",
    headers: buildProtectedHeaders(options),
    method: "POST",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans`,
    requestLabel: "新建户型"
  });
  return hydrateFloorplanWriteResponse(baseUrl, responsePayload);
}

export async function updateProjectFloorplan(projectId, floorplanId, payload, options = {}) {
  ensureProjectId(projectId, "更新户型");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法更新户型。");
  }

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新户型失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}`,
    requestLabel: "更新户型"
  });
  return hydrateFloorplanWriteResponse(baseUrl, responsePayload);
}

export async function saveProjectFloorplanEditSession(
  projectId,
  floorplanId,
  payload,
  options = {}
) {
  ensureProjectId(projectId, "保存户型编辑会话");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法保存户型编辑会话。");
  }

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "保存户型编辑会话失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/edit-session`,
    requestLabel: "保存户型编辑会话"
  });
  return hydrateFloorplanWriteResponse(baseUrl, responsePayload);
}

export async function deleteProjectFloorplan(projectId, floorplanId, options = {}) {
  ensureProjectId(projectId, "删除户型");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法删除户型。");
  }

  await requestApi({
    ...options,
    fallbackMessage: "删除户型失败。",
    headers: buildProtectedHeaders(options),
    method: "DELETE",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}`,
    requestLabel: "删除户型"
  });
}

export async function uploadProjectFloorplanImage(
  projectId,
  floorplanId,
  { file, kind, label },
  options = {}
) {
  ensureProjectId(projectId, "上传户型图片");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法上传户型图片。");
  }
  if (!(file instanceof Blob)) {
    throw new Error("缺少图片文件，无法上传户型图片。");
  }

  const { baseUrl, payload } = await requestApi({
    ...options,
    fallbackMessage: "上传户型图片失败。",
    formData: buildUploadFormData({ kind, label }, file),
    method: "POST",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/images`,
    requestLabel: "上传户型图片"
  });

  return hydrateFloorplanWriteResponse(baseUrl, payload);
}

export async function deleteProjectFloorplanImage(
  projectId,
  floorplanId,
  imageId,
  options = {}
) {
  ensureProjectId(projectId, "删除户型图片");
  if (!floorplanId || !imageId) {
    throw new Error("缺少图片标识，无法删除户型图片。");
  }

  const { baseUrl, payload } = await requestApi({
    ...options,
    fallbackMessage: "删除户型图片失败。",
    headers: buildProtectedHeaders(options),
    method: "DELETE",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/images/${encodeURIComponent(imageId)}`,
    requestLabel: "删除户型图片"
  });
  return hydrateFloorplanWriteResponse(baseUrl, payload);
}

export async function uploadProjectFloorplanPhoto(
  projectId,
  floorplanId,
  { file, spot_id, title },
  options = {}
) {
  ensureProjectId(projectId, "上传实拍图");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法上传实拍图。");
  }
  if (!(file instanceof Blob)) {
    throw new Error("缺少图片文件，无法上传实拍图。");
  }

  const { baseUrl, payload } = await requestApi({
    ...options,
    fallbackMessage: "上传实拍图失败。",
    formData: buildUploadFormData({ spot_id, title }, file),
    method: "POST",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/photos`,
    requestLabel: "上传实拍图"
  });

  return hydrateFloorplanWriteResponse(baseUrl, payload);
}

export async function deleteProjectFloorplanPhoto(
  projectId,
  floorplanId,
  photoId,
  options = {}
) {
  ensureProjectId(projectId, "删除实拍图");
  if (!floorplanId || !photoId) {
    throw new Error("缺少图片标识，无法删除实拍图。");
  }

  const { baseUrl, payload } = await requestApi({
    ...options,
    fallbackMessage: "删除实拍图失败。",
    headers: buildProtectedHeaders(options),
    method: "DELETE",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/photos/${encodeURIComponent(photoId)}`,
    requestLabel: "删除实拍图"
  });
  return hydrateFloorplanWriteResponse(baseUrl, payload);
}

export async function createProjectFloorplanNote(projectId, floorplanId, payload, options = {}) {
  ensureProjectId(projectId, "新增户型笔记");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法新增户型笔记。");
  }

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "新增户型笔记失败。",
    method: "POST",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/notes`,
    requestLabel: "新增户型笔记"
  });
  return hydrateFloorplanWriteResponse(baseUrl, responsePayload);
}

export async function updateProjectFloorplanDecisionTag(
  projectId,
  floorplanId,
  payload,
  options = {}
) {
  ensureProjectId(projectId, "更新户型标记");
  if (!floorplanId) {
    throw new Error("缺少 floorplan_id，无法更新户型标记。");
  }

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新户型标记失败。",
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/decision-tag`,
    requestLabel: "更新户型标记"
  });
  return responsePayload;
}

export async function createProjectNote(projectId, payload, options = {}) {
  ensureProjectId(projectId, "新增楼盘笔记");

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "新增楼盘笔记失败。",
    method: "POST",
    path: `/projects/${encodeURIComponent(projectId)}/notes`,
    requestLabel: "新增楼盘笔记"
  });
  return responsePayload;
}

export async function updateProjectFloorplanNote(
  projectId,
  floorplanId,
  noteId,
  payload,
  options = {}
) {
  ensureProjectId(projectId, "更新户型笔记");
  if (!floorplanId || !noteId) {
    throw new Error("缺少 note_id，无法更新户型笔记。");
  }

  const { baseUrl, payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新户型笔记失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/notes/${encodeURIComponent(noteId)}`,
    requestLabel: "更新户型笔记"
  });
  return hydrateFloorplanWriteResponse(baseUrl, responsePayload);
}

export async function updateProjectNote(projectId, noteId, payload, options = {}) {
  ensureProjectId(projectId, "更新楼盘笔记");
  if (!noteId) {
    throw new Error("缺少 note_id，无法更新楼盘笔记。");
  }

  const { payload: responsePayload } = await requestApi({
    ...options,
    body: payload,
    fallbackMessage: "更新楼盘笔记失败。",
    headers: buildProtectedHeaders(options),
    method: "PUT",
    path: `/projects/${encodeURIComponent(projectId)}/notes/${encodeURIComponent(noteId)}`,
    requestLabel: "更新楼盘笔记"
  });
  return responsePayload;
}

export async function deleteProjectFloorplanNote(
  projectId,
  floorplanId,
  noteId,
  options = {}
) {
  ensureProjectId(projectId, "删除户型笔记");
  if (!floorplanId || !noteId) {
    throw new Error("缺少 note_id，无法删除户型笔记。");
  }

  const { baseUrl, payload } = await requestApi({
    ...options,
    fallbackMessage: "删除户型笔记失败。",
    headers: buildProtectedHeaders(options),
    method: "DELETE",
    path: `/projects/${encodeURIComponent(projectId)}/floorplans/${encodeURIComponent(floorplanId)}/notes/${encodeURIComponent(noteId)}`,
    requestLabel: "删除户型笔记"
  });
  return hydrateFloorplanWriteResponse(baseUrl, payload);
}

export async function deleteProjectNote(projectId, noteId, options = {}) {
  ensureProjectId(projectId, "删除楼盘笔记");
  if (!noteId) {
    throw new Error("缺少 note_id，无法删除楼盘笔记。");
  }

  const { payload } = await requestApi({
    ...options,
    fallbackMessage: "删除楼盘笔记失败。",
    headers: buildProtectedHeaders(options),
    method: "DELETE",
    path: `/projects/${encodeURIComponent(projectId)}/notes/${encodeURIComponent(noteId)}`,
    requestLabel: "删除楼盘笔记"
  });
  return payload;
}

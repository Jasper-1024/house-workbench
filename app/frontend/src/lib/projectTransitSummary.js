const HUB_SEGMENTS = [
  {
    fieldName: "metro_commute_tianjin_minutes",
    label: "天津",
    legacyCode: "tj"
  },
  {
    fieldName: "metro_commute_tianjinxi_minutes",
    label: "天津西",
    legacyCode: "tjx"
  },
  {
    fieldName: "metro_commute_tianjinbei_minutes",
    label: "天津北",
    legacyCode: "tjb"
  }
];
const WALKING_METERS_PER_MINUTE = 80;

function buildLegacyMetroCommuteTargets(project) {
  if (!project || typeof project !== "object") {
    return [];
  }

  const explicitTargets = HUB_SEGMENTS.flatMap(({ fieldName, label, legacyCode }) => {
    const commuteMinutes = normalizeNumber(project?.[fieldName]);
    if (!Number.isFinite(commuteMinutes)) {
      return [];
    }

    return [
      {
        target_code: legacyCode,
        target_label: label,
        commute_minutes: Math.trunc(commuteMinutes)
      }
    ];
  });
  if (explicitTargets.length > 0) {
    return explicitTargets;
  }

  const hubCode =
    typeof project?.metro_commute_hub_code === "string"
      ? project.metro_commute_hub_code.trim().toLowerCase()
      : "";
  const commuteMinutes = normalizeNumber(project?.metro_commute_minutes);
  const legacyHub = HUB_SEGMENTS.find((segment) => segment.legacyCode === hubCode);
  if (!legacyHub || !Number.isFinite(commuteMinutes)) {
    return [];
  }

  return [
    {
      target_code: legacyHub.legacyCode,
      target_label: legacyHub.label,
      commute_minutes: Math.trunc(commuteMinutes)
    }
  ];
}

function normalizeText(value) {
  if (value === null || value === undefined) {
    return "";
  }
  return String(value).trim();
}

function normalizeNumber(value) {
  if (value === null || value === undefined || value === "") {
    return Number.NaN;
  }
  return Number(value);
}

function estimateWalkingMinutes(distanceMeters) {
  const normalized = normalizeNumber(distanceMeters);
  if (!Number.isFinite(normalized) || normalized < 0) {
    return Number.NaN;
  }
  if (normalized === 0) {
    return 0;
  }
  return Math.max(1, Math.ceil(normalized / WALKING_METERS_PER_MINUTE));
}

function normalizeTargetCode(value) {
  const normalized = normalizeText(value).toLowerCase();
  return normalized || "";
}

function resolveTargetLabel(targetCode, targetLabel) {
  const normalizedLabel = normalizeText(targetLabel);
  if (normalizedLabel) {
    return normalizedLabel;
  }

  const matchedHub = HUB_SEGMENTS.find((segment) => segment.legacyCode === targetCode);
  return matchedHub?.label || normalizeText(targetCode);
}

export function normalizeMetroCommuteTargets(value) {
  if (!Array.isArray(value)) {
    if (!value || typeof value !== "object") {
      return [];
    }

    if (Array.isArray(value.metro_commute_targets)) {
      return normalizeMetroCommuteTargets(value.metro_commute_targets);
    }

    return buildLegacyMetroCommuteTargets(value);
  }

  return value.flatMap((item) => {
    if (!item || typeof item !== "object") {
      return [];
    }

    const targetCode = normalizeTargetCode(item.target_code ?? item.code);
    const targetLabel = resolveTargetLabel(
      targetCode,
      item.target_label ?? item.label
    );
    const commuteMinutes = normalizeNumber(
      item.commute_minutes ?? item.minutes
    );
    if (!targetLabel || !Number.isFinite(commuteMinutes)) {
      return [];
    }

    return [
      {
        target_code: targetCode,
        target_label: targetLabel,
        commute_minutes: Math.trunc(commuteMinutes)
      }
    ];
  });
}

export function buildMetroCommuteTargetDrafts(value) {
  return normalizeMetroCommuteTargets(value).map((target) => ({
    target_code: target.target_code ?? "",
    target_label: target.target_label,
    commute_minutes: String(target.commute_minutes)
  }));
}

export function createEmptyMetroCommuteTargetDraft() {
  return {
    target_code: "",
    target_label: "",
    commute_minutes: ""
  };
}

export function compactMetroCommuteTargetDrafts(value) {
  if (!Array.isArray(value)) {
    return [];
  }

  return value.flatMap((item) => {
    if (!item || typeof item !== "object") {
      return [];
    }

    const target_code = normalizeText(item.target_code ?? item.code);
    const target_label = normalizeText(item.target_label ?? item.label);
    const commute_minutes = normalizeText(
      item.commute_minutes ?? item.minutes
    );
    if (!target_label && !commute_minutes) {
      return [];
    }
    return [
      {
        target_code,
        target_label,
        commute_minutes
      }
    ];
  });
}

function buildHubSegments(project, walkingMinutes) {
  return normalizeMetroCommuteTargets(project).map(
    (target) =>
      `${target.target_label} ${Math.trunc(target.commute_minutes + walkingMinutes)}min`
  );
}

export function buildProjectMetroSummary(project) {
  if (!project || typeof project !== "object") {
    return "";
  }

  const stationName =
    typeof project.metro_station_name === "string" ? project.metro_station_name.trim() : "";
  const walkingDistanceMeters = normalizeNumber(project.metro_walking_distance_meters);
  const walkingMinutes = estimateWalkingMinutes(project.metro_walking_distance_meters);
  const hubSegments = buildHubSegments(project, walkingMinutes);

  if (stationName && Number.isFinite(walkingDistanceMeters) && Number.isFinite(walkingMinutes) && hubSegments.length > 0) {
    return `${stationName} ${Math.trunc(walkingDistanceMeters)}m/${hubSegments.join(" ")}`;
  }

  const explicitSummary =
    typeof project.metro_commute_summary_text === "string"
      ? project.metro_commute_summary_text.trim()
      : "";
  return explicitSummary;
}

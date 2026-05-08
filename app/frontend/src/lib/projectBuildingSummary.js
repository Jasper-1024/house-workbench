const BUILDING_STATUS_META = {
  available: {
    code: "available",
    label: "在售",
    tone: "is-available"
  },
  pending: {
    code: "pending",
    label: "锁定",
    tone: "is-pending"
  },
  sold: {
    code: "sold",
    label: "已售",
    tone: "is-sold"
  },
  unknown: {
    code: "unknown",
    label: "待核",
    tone: "is-unknown"
  }
};

const ROOM_TO_FLOORPLAN_STRICT_AREA_DELTA = 1;
const ROOM_TO_FLOORPLAN_RELAXED_AREA_DELTA = 6;

function normalizeComparableLabel(value) {
  return String(value ?? "")
    .replaceAll(/\s+/g, "")
    .trim()
    .toLowerCase();
}

function extractRoomNumericArea(room) {
  const parsedTextArea = extractBuildingNumericToken(
    room?.building_area_text ?? room?.areaLabel
  );
  if (parsedTextArea !== null) {
    return parsedTextArea;
  }

  if (
    typeof room?.building_area_sqm === "number" &&
    Number.isFinite(room.building_area_sqm)
  ) {
    return room.building_area_sqm;
  }

  return null;
}

export function extractBuildingNumericToken(value) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }
  if (typeof value !== "string") {
    return null;
  }

  const match = value.match(/-?\d+(?:\.\d+)?/);
  if (!match) {
    return null;
  }

  const parsed = Number(match[0]);
  return Number.isFinite(parsed) ? parsed : null;
}

export function formatCompactNumericToken(value) {
  if (!Number.isFinite(value)) {
    return null;
  }

  if (Math.abs(value - Math.round(value)) < 0.000001) {
    return String(Math.round(value));
  }

  return String(value);
}

function normalizeRoomStatusCode(statusCode, statusColor = null) {
  const normalized = String(statusCode ?? "")
    .trim()
    .toLowerCase();

  if (
    [
      "available",
      "unsold",
      "onsale",
      "for_sale",
      "for-sale",
      "在售",
      "未售",
      "可售"
    ].includes(normalized)
  ) {
    return "available";
  }

  if (
    [
      "pending",
      "locked",
      "lock",
      "认购",
      "锁定",
      "受理"
    ].includes(normalized)
  ) {
    return "pending";
  }

  if (["sold", "已售", "售罄"].includes(normalized)) {
    return "sold";
  }

  const color = String(statusColor ?? "")
    .trim()
    .toLowerCase();
  if (["#33cc00", "#00cc00", "rgb(51,204,0)"].includes(color)) {
    return "available";
  }
  if (["#ff0000", "rgb(255,0,0)"].includes(color)) {
    return "sold";
  }
  if (["#ffcc99", "#ff9900", "rgb(255,204,153)"].includes(color)) {
    return "pending";
  }

  return "unknown";
}

export function getBuildingStatusMeta(room) {
  const code =
    typeof room === "string"
      ? normalizeRoomStatusCode(room)
      : normalizeRoomStatusCode(room?.status_code, room?.status_color);
  return BUILDING_STATUS_META[code] || BUILDING_STATUS_META.unknown;
}

export function normalizeBuildingDisplayName(project, building) {
  const rawName = String(building?.building_name || "").trim();
  if (!rawName) {
    return "楼栋";
  }

  let normalized = rawName;
  const projectNameCandidates = [
    project?.display_name,
    project?.marketing_name,
    project?.development_name
  ]
    .filter((value) => value !== null && value !== undefined && value !== "")
    .map((value) => String(value).trim())
    .sort((left, right) => right.length - left.length);

  projectNameCandidates.forEach((candidate) => {
    if (candidate && normalized.startsWith(candidate)) {
      normalized = normalized.slice(candidate.length).trim();
    }
  });

  const normalizedBuildingNumber = normalized.match(/^(\d+)\s*(?:#|号楼|号|栋|幢)?$/);
  if (normalizedBuildingNumber) {
    return `${normalizedBuildingNumber[1]}#`;
  }

  return normalized || rawName;
}

export function buildFloorplanAreaLabel(floorplan) {
  const numericValue =
    extractBuildingNumericToken(floorplan?.layout_area_text) ??
    extractBuildingNumericToken(floorplan?.layout_name);
  if (numericValue !== null) {
    return `${formatCompactNumericToken(numericValue)}㎡`;
  }

  return String(floorplan?.layout_area_text || floorplan?.layout_name || "").trim();
}

export function buildRoomAreaLabel(room) {
  const numericValue =
    extractBuildingNumericToken(room?.building_area_text) ??
    (typeof room?.building_area_sqm === "number" && Number.isFinite(room.building_area_sqm)
      ? room.building_area_sqm
      : null);
  if (numericValue !== null) {
    return `${formatCompactNumericToken(numericValue)}㎡`;
  }

  return String(room?.building_area_text || "").trim();
}

export function getBuildingRooms(building) {
  return Array.isArray(building?.rooms) ? building.rooms : [];
}

function formatAreaSummaryLabel(label, { includeUnit = true, truncateToInteger = false } = {}) {
  const numericValue = extractBuildingNumericToken(label);
  if (numericValue === null) {
    return String(label ?? "").trim();
  }

  const formattedValue = truncateToInteger
    ? String(Math.trunc(numericValue))
    : formatCompactNumericToken(numericValue);

  if (!formattedValue) {
    return "";
  }

  return includeUnit ? `${formattedValue}㎡` : formattedValue;
}

function buildSortedAreaSummary(labels) {
  const uniqueLabels = Array.from(new Set(labels.filter(Boolean))).sort((left, right) => {
    const leftValue = extractBuildingNumericToken(left);
    const rightValue = extractBuildingNumericToken(right);
    if (leftValue !== null && rightValue !== null) {
      return leftValue - rightValue;
    }
    if (leftValue !== null) {
      return -1;
    }
    if (rightValue !== null) {
      return 1;
    }
    return left.localeCompare(right, "zh-Hans-CN-u-kn-true");
  });

  return uniqueLabels.length > 0 ? uniqueLabels.join(",") : null;
}

export function buildBuildingAreaSummary(
  building,
  { includeUnit = true, truncateToInteger = false } = {}
) {
  const roomAreaSummary = buildSortedAreaSummary(
    getBuildingRooms(building).map((room) =>
      formatAreaSummaryLabel(buildRoomAreaLabel(room), {
        includeUnit,
        truncateToInteger
      })
    )
  );
  if (roomAreaSummary) {
    return roomAreaSummary;
  }

  return buildSortedAreaSummary(
    (Array.isArray(building?.floorplans) ? building.floorplans : []).map((floorplan) =>
      formatAreaSummaryLabel(buildFloorplanAreaLabel(floorplan), {
        includeUnit,
        truncateToInteger
      })
    )
  );
}

export function buildFloorplanRoomCounts(floorplan) {
  return {
    available: Math.max(0, Number(floorplan?.available_room_count) || 0),
    pending: Math.max(0, Number(floorplan?.pending_room_count) || 0),
    sold: Math.max(0, Number(floorplan?.sold_room_count) || 0),
    unknown: Math.max(0, Number(floorplan?.unknown_room_count) || 0)
  };
}

function buildRoomCountsFromRooms(rooms) {
  return rooms.reduce(
    (summary, room) => {
      const status = getBuildingStatusMeta(room).code;
      if (status === "available") {
        summary.available += 1;
      } else if (status === "pending") {
        summary.pending += 1;
      } else if (status === "sold") {
        summary.sold += 1;
      } else {
        summary.unknown += 1;
      }
      return summary;
    },
    {
      available: 0,
      pending: 0,
      sold: 0,
      unknown: 0
    }
  );
}

export function buildBuildingRoomCounts(building) {
  const rooms = getBuildingRooms(building);
  if (rooms.length > 0) {
    return buildRoomCountsFromRooms(rooms);
  }

  const floorplans = Array.isArray(building?.floorplans) ? building.floorplans : [];
  return floorplans.reduce(
    (summary, floorplan) => {
      const counts = buildFloorplanRoomCounts(floorplan);
      return {
        available: summary.available + counts.available,
        pending: summary.pending + counts.pending,
        sold: summary.sold + counts.sold,
        unknown: summary.unknown + counts.unknown
      };
    },
    {
      available: 0,
      pending: 0,
      sold: 0,
      unknown: 0
    }
  );
}

function buildProjectRoomCountsFromFields(project) {
  const availableCount = Math.max(0, Number(project?.sales_available_room_count) || 0);
  const pendingCount = Math.max(0, Number(project?.sales_pending_room_count) || 0);
  const soldCount = Math.max(0, Number(project?.sales_sold_room_count) || 0);
  const unknownCount = Math.max(0, Number(project?.sales_unknown_room_count) || 0);
  const totalCount =
    Number.isFinite(Number(project?.sales_total_room_count))
      ? Math.max(0, Number(project?.sales_total_room_count) || 0)
      : availableCount + pendingCount + soldCount + unknownCount;

  if (totalCount <= 0) {
    return null;
  }

  return {
    available: availableCount,
    pending: pendingCount,
    sold: soldCount,
    total: totalCount,
    unknown: unknownCount,
  };
}

export function buildProjectSalesSummary(project) {
  const fieldCounts = buildProjectRoomCountsFromFields(project);
  const counts = fieldCounts
    ? fieldCounts
    : (Array.isArray(project?.buildings) ? project.buildings : []).reduce(
        (summary, building) => {
          const buildingCounts = buildBuildingRoomCounts(building);
          return {
            available: summary.available + buildingCounts.available,
            pending: summary.pending + buildingCounts.pending,
            sold: summary.sold + buildingCounts.sold,
            total:
              summary.total +
              buildingCounts.available +
              buildingCounts.pending +
              buildingCounts.sold +
              buildingCounts.unknown,
            unknown: summary.unknown + buildingCounts.unknown,
          };
        },
        {
          available: 0,
          pending: 0,
          sold: 0,
          total: 0,
          unknown: 0,
        }
      );

  const hasSalesData = counts.total > 0;
  return {
    availableCount: counts.available,
    availableRatePercent: hasSalesData ? Math.round((counts.available / counts.total) * 100) : null,
    hasSalesData,
    pendingCount: counts.pending,
    soldCount: counts.sold,
    soldRatePercent: hasSalesData ? Math.round((counts.sold / counts.total) * 100) : null,
    totalCount: counts.total,
    unknownCount: counts.unknown,
  };
}

export function buildProjectSalesHeadline(projectOrSummary) {
  const summary =
    projectOrSummary && typeof projectOrSummary === "object" && "hasSalesData" in projectOrSummary
      ? projectOrSummary
      : buildProjectSalesSummary(projectOrSummary);

  if (!summary?.hasSalesData || summary.totalCount <= 0) {
    return "";
  }

  return `余 ${summary.availableCount}/${summary.totalCount} · 成交 ${summary.soldRatePercent}%`;
}

export function buildCompactProjectSalesHeadline(projectOrSummary) {
  const summary =
    projectOrSummary && typeof projectOrSummary === "object" && "hasSalesData" in projectOrSummary
      ? projectOrSummary
      : buildProjectSalesSummary(projectOrSummary);

  if (!summary?.hasSalesData || summary.totalCount <= 0) {
    return "";
  }

  return `${summary.availableCount}/${summary.totalCount} ${summary.soldRatePercent}%`;
}

export function buildFloorLabels(values) {
  const rawLabels = Array.isArray(values) ? values : [];
  const uniqueLabels = new Map();

  rawLabels.forEach((value, index) => {
    const text = String(value ?? "").trim();
    if (!text) {
      return;
    }
    const numericValue = extractBuildingNumericToken(text);
    const normalizedText =
      numericValue !== null ? `${formatCompactNumericToken(numericValue)}F` : text;
    if (!uniqueLabels.has(normalizedText)) {
      uniqueLabels.set(normalizedText, {
        numericValue,
        sortIndex: index,
        text: normalizedText
      });
    }
  });

  return Array.from(uniqueLabels.values())
    .sort((left, right) => {
      if (left.numericValue !== null && right.numericValue !== null) {
        return right.numericValue - left.numericValue;
      }
      if (left.numericValue !== null) {
        return -1;
      }
      if (right.numericValue !== null) {
        return 1;
      }
      return left.sortIndex - right.sortIndex;
    })
    .map((item) => item.text);
}

export function buildBuildingTopFloorLabel(building) {
  const roomFloorLabels = buildFloorLabels(getBuildingRooms(building).map((room) => room?.floor_no));
  if (roomFloorLabels.length > 0) {
    return roomFloorLabels[0];
  }

  const floorLabels = buildFloorLabels(
    (Array.isArray(building?.floorplans) ? building.floorplans : []).flatMap((floorplan) =>
      Array.isArray(floorplan?.available_floors) ? floorplan.available_floors : []
    )
  );

  return floorLabels[0] || null;
}

export function buildBuildingFloorSpanLabel(building) {
  const roomFloorLabels = buildFloorLabels(getBuildingRooms(building).map((room) => room?.floor_no));
  const floorLabels =
    roomFloorLabels.length > 0
      ? roomFloorLabels
      : buildFloorLabels(
          (Array.isArray(building?.floorplans) ? building.floorplans : []).flatMap((floorplan) =>
            Array.isArray(floorplan?.available_floors) ? floorplan.available_floors : []
          )
        );

  if (floorLabels.length === 0) {
    return null;
  }
  if (floorLabels.length === 1) {
    return floorLabels[0];
  }

  return `${floorLabels[0]}-${floorLabels[floorLabels.length - 1]}`;
}

export function buildFloorplanSecondaryLabel(floorplan) {
  const areaLabel = buildFloorplanAreaLabel(floorplan);
  const candidates = [floorplan?.layout_name, floorplan?.layout_structure]
    .map((value) => String(value ?? "").trim())
    .filter(Boolean)
    .filter((value, index, values) => values.indexOf(value) === index)
    .filter((value) => normalizeComparableLabel(value) !== normalizeComparableLabel(areaLabel));

  return candidates.join(" · ");
}

export function buildFloorplanPriceText(floorplan) {
  return (
    floorplan?.price_text ||
    floorplan?.price_total_effective_text ||
    floorplan?.price_total_text ||
    floorplan?.price_reference_text ||
    ""
  );
}

export function buildFloorplanAvailableFloorLabels(floorplan) {
  return buildFloorLabels(floorplan?.available_floors);
}

function buildFloorplanIdentitySet(floorplan) {
  return new Set(
    [floorplan?.floorplan_id, floorplan?.source_hxid]
      .map((value) => normalizeComparableLabel(value))
      .filter(Boolean)
  );
}

function buildFloorplanAreaCandidates(floorplan) {
  return Array.from(
    new Set(
      [floorplan?.layout_area_text, floorplan?.layout_name, floorplan?.building_area_text]
        .map((value) => extractBuildingNumericToken(value))
        .filter((value) => Number.isFinite(value))
        .map((value) => Number(value))
    )
  );
}

function buildFloorplanComparableNames(floorplan) {
  return new Set(
    [floorplan?.layout_name, floorplan?.layout_structure, floorplan?.layout_area_text]
      .map((value) => normalizeComparableLabel(value))
      .filter(Boolean)
  );
}

function hasSharedIdentity(left, right) {
  const leftIds = buildFloorplanIdentitySet(left);
  const rightIds = buildFloorplanIdentitySet(right);
  return Array.from(leftIds).some((value) => rightIds.has(value));
}

function hasCloseAreaMatch(left, right) {
  const leftAreas = buildFloorplanAreaCandidates(left);
  const rightAreas = buildFloorplanAreaCandidates(right);

  if (leftAreas.length === 0 || rightAreas.length === 0) {
    return false;
  }

  return leftAreas.some((leftArea) =>
    rightAreas.some((rightArea) => Math.abs(leftArea - rightArea) <= 1)
  );
}

function hasSharedComparableName(left, right) {
  const leftNames = buildFloorplanComparableNames(left);
  const rightNames = buildFloorplanComparableNames(right);
  return Array.from(leftNames).some((value) => rightNames.has(value));
}

function floorplansLikelyMatch(targetFloorplan, candidateFloorplan) {
  if (!targetFloorplan || !candidateFloorplan) {
    return false;
  }

  if (hasSharedIdentity(targetFloorplan, candidateFloorplan)) {
    return true;
  }

  if (!hasCloseAreaMatch(targetFloorplan, candidateFloorplan)) {
    return false;
  }

  const targetStructure = normalizeComparableLabel(targetFloorplan?.layout_structure);
  const candidateStructure = normalizeComparableLabel(candidateFloorplan?.layout_structure);
  if (targetStructure && candidateStructure) {
    return targetStructure === candidateStructure;
  }

  return hasSharedComparableName(targetFloorplan, candidateFloorplan);
}

function roomLikelyMatchesFloorplan(room, targetFloorplan, matchedBuildingFloorplans) {
  if (!room || !targetFloorplan) {
    return false;
  }

  const targetIds = buildFloorplanIdentitySet(targetFloorplan);
  const roomSourceHxid = normalizeComparableLabel(room?.source_hxid);
  if (roomSourceHxid && targetIds.has(roomSourceHxid)) {
    return true;
  }

  const candidateIds = new Set(
    matchedBuildingFloorplans.flatMap((floorplan) =>
      Array.from(buildFloorplanIdentitySet(floorplan))
    )
  );
  if (roomSourceHxid && candidateIds.has(roomSourceHxid)) {
    return true;
  }

  const roomArea =
    extractBuildingNumericToken(room?.building_area_text) ??
    (typeof room?.building_area_sqm === "number" && Number.isFinite(room.building_area_sqm)
      ? room.building_area_sqm
      : null);
  if (!Number.isFinite(roomArea)) {
    return false;
  }

  return buildFloorplanAreaCandidates(targetFloorplan).some(
    (areaValue) => Math.abs(areaValue - roomArea) <= 1
  );
}

function buildRoomCountsTotal(counts) {
  return counts.available + counts.pending + counts.sold + counts.unknown;
}

function buildFloorplanAvailabilitySegment(project, match) {
  const displayName = normalizeBuildingDisplayName(project, match.building);
  if (!displayName) {
    return null;
  }

  if (match.availableCount <= 0) {
    return null;
  }

  if (match.availableCount <= 3 && match.availableFloorLabels.length > 0) {
    return `${displayName}(${match.availableFloorLabels.join(",")})`;
  }

  return `${displayName}(${match.availableCount})`;
}

export function buildProjectFloorplanSalesSummary(project, floorplan) {
  const buildings = Array.isArray(project?.buildings) ? project.buildings : [];
  const counts = {
    available: 0,
    pending: 0,
    sold: 0,
    unknown: 0
  };
  const buildingMatches = [];

  buildings
    .slice()
    .sort(compareBuildings)
    .forEach((building) => {
      const buildingFloorplans = Array.isArray(building?.floorplans) ? building.floorplans : [];
      const matchedBuildingFloorplans = buildingFloorplans.filter((candidateFloorplan) =>
        floorplansLikelyMatch(floorplan, candidateFloorplan)
      );

      if (matchedBuildingFloorplans.length === 0) {
        return;
      }

      const buildingCounts = matchedBuildingFloorplans.reduce(
        (summary, matchedFloorplan) => {
          const matchedCounts = buildFloorplanRoomCounts(matchedFloorplan);
          return {
            available: summary.available + matchedCounts.available,
            pending: summary.pending + matchedCounts.pending,
            sold: summary.sold + matchedCounts.sold,
            unknown: summary.unknown + matchedCounts.unknown
          };
        },
        {
          available: 0,
          pending: 0,
          sold: 0,
          unknown: 0
        }
      );

      counts.available += buildingCounts.available;
      counts.pending += buildingCounts.pending;
      counts.sold += buildingCounts.sold;
      counts.unknown += buildingCounts.unknown;

      const matchedAvailableRooms = getBuildingRooms(building).filter(
        (room) =>
          getBuildingStatusMeta(room).code === "available" &&
          roomLikelyMatchesFloorplan(room, floorplan, matchedBuildingFloorplans)
      );
      const availableFloorLabels =
        matchedAvailableRooms.length > 0
          ? buildFloorLabels(matchedAvailableRooms.map((room) => room?.floor_no))
          : buildFloorLabels(
              matchedBuildingFloorplans.flatMap((matchedFloorplan) =>
                Array.isArray(matchedFloorplan?.available_floors)
                  ? matchedFloorplan.available_floors
                  : []
              )
            );

      buildingMatches.push({
        availableCount: buildingCounts.available,
        availableFloorLabels,
        building,
        counts: buildingCounts
      });
    });

  const totalCount = buildRoomCountsTotal(counts);
  const soldRatePercent =
    totalCount > 0 ? Math.round((counts.sold / totalCount) * 100) : null;
  const availableRatePercent =
    totalCount > 0 ? Math.round((counts.available / totalCount) * 100) : null;
  const availabilitySegments = buildingMatches
    .map((match) => buildFloorplanAvailabilitySegment(project, match))
    .filter(Boolean);

  return {
    availabilitySegments,
    availabilityText:
      availabilitySegments.length > 0
        ? availabilitySegments.join(", ")
        : totalCount > 0
          ? "已清空"
          : null,
    availableCount: counts.available,
    availableRatePercent,
    buildingMatches,
    hasSalesData: totalCount > 0,
    pendingCount: counts.pending,
    soldCount: counts.sold,
    soldRatePercent,
    totalCount,
    unknownCount: counts.unknown
  };
}

export function findProjectFloorplanMatch(project, room) {
  const floorplans = Array.isArray(project?.media?.floorplans) ? project.media.floorplans : [];
  if (floorplans.length === 0 || !room || typeof room !== "object") {
    return null;
  }

  const roomIdentityValues = new Set(
    [room?.source_hxid, room?.floorplan_id]
      .map((value) => normalizeComparableLabel(value))
      .filter(Boolean)
  );
  const identityMatch = floorplans.find((floorplan) =>
    Array.from(buildFloorplanIdentitySet(floorplan)).some((value) =>
      roomIdentityValues.has(value)
    )
  );
  if (identityMatch) {
    return {
      floorplan: identityMatch,
      index: floorplans.indexOf(identityMatch),
      matchType: "identity"
    };
  }

  const roomArea = extractRoomNumericArea(room);
  if (!Number.isFinite(roomArea)) {
    return null;
  }

  const areaCandidates = floorplans
    .map((floorplan, index) => {
      const floorplanAreas = buildFloorplanAreaCandidates(floorplan);
      if (floorplanAreas.length === 0) {
        return null;
      }

      return {
        bestDelta: Math.min(
          ...floorplanAreas.map((areaValue) => Math.abs(areaValue - roomArea))
        ),
        floorplan,
        index
      };
    })
    .filter(Boolean)
    .sort((left, right) => left.bestDelta - right.bestDelta || left.index - right.index);

  const strictAreaMatch = areaCandidates.find(
    (candidate) => candidate.bestDelta <= ROOM_TO_FLOORPLAN_STRICT_AREA_DELTA
  );
  if (strictAreaMatch) {
    return {
      floorplan: strictAreaMatch.floorplan,
      index: strictAreaMatch.index,
      matchType: "area_strict"
    };
  }

  const relaxedAreaCandidates = areaCandidates.filter(
    (candidate) => candidate.bestDelta <= ROOM_TO_FLOORPLAN_RELAXED_AREA_DELTA
  );
  if (relaxedAreaCandidates.length === 0) {
    return null;
  }

  if (
    relaxedAreaCandidates.length > 1 &&
    Math.abs(relaxedAreaCandidates[0].bestDelta - relaxedAreaCandidates[1].bestDelta) <
      0.000001
  ) {
    return null;
  }

  return {
    floorplan: relaxedAreaCandidates[0].floorplan,
    index: relaxedAreaCandidates[0].index,
    matchType: "area_relaxed"
  };
}

function compareBuildings(left, right) {
  const leftSortOrder = Number.isFinite(left?.sort_order)
    ? left.sort_order
    : Number.MAX_SAFE_INTEGER;
  const rightSortOrder = Number.isFinite(right?.sort_order)
    ? right.sort_order
    : Number.MAX_SAFE_INTEGER;
  if (leftSortOrder !== rightSortOrder) {
    return leftSortOrder - rightSortOrder;
  }

  const leftName = String(left?.building_name || "");
  const rightName = String(right?.building_name || "");
  return leftName.localeCompare(rightName, "zh-Hans-CN-u-kn-true");
}

export function hasBuildingSalesSummary(building) {
  if (!building || typeof building !== "object") {
    return false;
  }

  const rooms = getBuildingRooms(building);
  if (rooms.length > 0) {
    return true;
  }

  const floorplans = Array.isArray(building.floorplans) ? building.floorplans : [];
  if (floorplans.length === 0) {
    return false;
  }

  return floorplans.some((floorplan) => {
    const counts = buildFloorplanRoomCounts(floorplan);
    return (
      Boolean(buildFloorplanAreaLabel(floorplan)) ||
      Boolean(buildFloorplanSecondaryLabel(floorplan)) ||
      Boolean(buildFloorplanPriceText(floorplan)) ||
      buildFloorplanAvailableFloorLabels(floorplan).length > 0 ||
      counts.available + counts.pending + counts.sold + counts.unknown > 0
    );
  });
}

function normalizeUnitLabel(value) {
  const text = String(value ?? "").trim();
  return text || "未分单元";
}

function buildColumnRoomLabel(room) {
  const roomNo = String(room?.room_no ?? "").trim();
  const floorNo = String(room?.floor_no ?? "")
    .trim()
    .replace(/[^\d-]/g, "");

  if (roomNo && floorNo && roomNo.startsWith(floorNo) && roomNo.length > floorNo.length) {
    return roomNo.slice(floorNo.length);
  }

  const trailingDigits = roomNo.match(/(\d{1,4})$/);
  if (trailingDigits) {
    return trailingDigits[1].slice(-2);
  }

  return roomNo || "--";
}

function buildColumnKey(room) {
  return `${normalizeUnitLabel(room?.unit_no)}::${buildColumnRoomLabel(room)}`;
}

function compareTextWithNumericFallback(left, right) {
  const leftValue = extractBuildingNumericToken(left);
  const rightValue = extractBuildingNumericToken(right);
  if (leftValue !== null && rightValue !== null && leftValue !== rightValue) {
    return leftValue - rightValue;
  }
  return String(left ?? "").localeCompare(String(right ?? ""), "zh-Hans-CN-u-kn-true");
}

function resolveDominantAreaLabel(rooms) {
  const counts = new Map();
  rooms.forEach((room) => {
    const areaLabel = buildRoomAreaLabel(room);
    if (!areaLabel) {
      return;
    }
    counts.set(areaLabel, (counts.get(areaLabel) || 0) + 1);
  });

  return Array.from(counts.entries())
    .sort((left, right) => {
      if (right[1] !== left[1]) {
        return right[1] - left[1];
      }
      return compareTextWithNumericFallback(left[0], right[0]);
    })
    .map(([label]) => label)[0] || null;
}

export function buildBuildingRoomMatrix(building) {
  const rooms = getBuildingRooms(building);
  if (rooms.length === 0) {
    return {
      columns: [],
      floorCount: 0,
      roomCount: 0,
      rows: [],
      unitCount: 0
    };
  }

  const columnBuckets = new Map();
  const rowBuckets = new Map();
  const unitLabels = new Set();

  rooms.forEach((room, index) => {
    const unitLabel = normalizeUnitLabel(room?.unit_no);
    const floorLabel = buildFloorLabels([room?.floor_no])[0] || `楼层 ${index + 1}`;
    const roomLabel = buildColumnRoomLabel(room);
    const columnKey = buildColumnKey(room);
    unitLabels.add(unitLabel);

    if (!columnBuckets.has(columnKey)) {
      columnBuckets.set(columnKey, {
        key: columnKey,
        roomLabel,
        rooms: [],
        unitLabel
      });
    }
    columnBuckets.get(columnKey).rooms.push(room);

    if (!rowBuckets.has(floorLabel)) {
      rowBuckets.set(floorLabel, {
        cells: new Map(),
        floorLabel
      });
    }
    rowBuckets.get(floorLabel).cells.set(columnKey, room);
  });

  const columns = Array.from(columnBuckets.values())
    .sort((left, right) => {
      const unitComparison = compareTextWithNumericFallback(left.unitLabel, right.unitLabel);
      if (unitComparison !== 0) {
        return unitComparison;
      }
      return compareTextWithNumericFallback(left.roomLabel, right.roomLabel);
    })
    .map((bucket) => {
      const areaLabel = resolveDominantAreaLabel(bucket.rooms);
      return {
        areaLabel,
        key: bucket.key,
        roomLabel: bucket.roomLabel,
        unitLabel: bucket.unitLabel
      };
    });

  const rows = Array.from(rowBuckets.values())
    .sort(
      (left, right) =>
        compareTextWithNumericFallback(right.floorLabel, left.floorLabel)
    )
    .map((row) => ({
      floorLabel: row.floorLabel,
      key: row.floorLabel,
      cells: columns.map((column) => {
        const room = row.cells.get(column.key);
        if (!room) {
          return null;
        }

        const statusMeta = getBuildingStatusMeta(room);
        const areaLabel = buildRoomAreaLabel(room);
        const isAreaVariant =
          Boolean(areaLabel) &&
          Boolean(column.areaLabel) &&
          normalizeComparableLabel(areaLabel) !== normalizeComparableLabel(column.areaLabel);

        return {
          accessibilityLabel: `${row.floorLabel} ${column.unitLabel} ${String(room?.room_no ?? "").trim() || column.roomLabel} ${statusMeta.label}`,
          areaLabel,
          isAreaVariant,
          rawRoom: room,
          roomNo: String(room?.room_no ?? "").trim() || null,
          sourceHxid: room?.source_hxid || null,
          statusCode: statusMeta.code,
          statusLabel: statusMeta.label,
          statusTone: statusMeta.tone
        };
      })
    }));

  return {
    columns,
    floorCount: rows.length,
    roomCount: rooms.length,
    rows,
    unitCount: unitLabels.size
  };
}

export function getProjectBuildingsWithSales(project) {
  return (Array.isArray(project?.buildings) ? project.buildings : [])
    .filter(hasBuildingSalesSummary)
    .slice()
    .sort(compareBuildings);
}

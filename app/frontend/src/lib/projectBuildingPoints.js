import {
  getRenderableBoundaryPolygons,
  isPointInsideBoundary
} from "./projectGeometry.js";

function isFiniteCoordinate(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function normalizeCoordinate(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }
  const numeric = Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

function normalizeBuildingName(value) {
  if (typeof value !== "string") {
    return null;
  }

  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function normalizeProjectPoint(project) {
  const longitude_gcj02 = normalizeCoordinate(project?.longitude_gcj02);
  const latitude_gcj02 = normalizeCoordinate(project?.latitude_gcj02);
  if (!isFiniteCoordinate(longitude_gcj02) || !isFiniteCoordinate(latitude_gcj02)) {
    return null;
  }

  return {
    longitude_gcj02,
    latitude_gcj02
  };
}

function resolveProjectBoundary(project) {
  return project?.boundary || project?.boundary_summary || null;
}

function calculateRingArea(ring) {
  if (!Array.isArray(ring) || ring.length < 3) {
    return 0;
  }

  let area = 0;
  for (let index = 0; index < ring.length; index += 1) {
    const current = ring[index];
    const next = ring[(index + 1) % ring.length];
    area += current.lng * next.lat - next.lng * current.lat;
  }
  return area / 2;
}

function buildRingBBox(ring) {
  return ring.reduce(
    (bbox, point) => ({
      minLng: Math.min(bbox.minLng, point.lng),
      maxLng: Math.max(bbox.maxLng, point.lng),
      minLat: Math.min(bbox.minLat, point.lat),
      maxLat: Math.max(bbox.maxLat, point.lat)
    }),
    {
      minLng: Number.POSITIVE_INFINITY,
      maxLng: Number.NEGATIVE_INFINITY,
      minLat: Number.POSITIVE_INFINITY,
      maxLat: Number.NEGATIVE_INFINITY
    }
  );
}

function pickLargestOuterRing(boundary) {
  const polygons = getRenderableBoundaryPolygons(boundary);
  if (polygons.length === 0) {
    return [];
  }

  return polygons
    .map((polygon) => polygon?.[0] || [])
    .filter((ring) => ring.length >= 3)
    .sort(
      (left, right) =>
        Math.abs(calculateRingArea(right)) - Math.abs(calculateRingArea(left))
    )[0] || [];
}

function pointDistanceSquared(left, right) {
  const deltaLng = left.longitude_gcj02 - right.longitude_gcj02;
  const deltaLat = left.latitude_gcj02 - right.latitude_gcj02;
  return deltaLng * deltaLng + deltaLat * deltaLat;
}

function buildPointKey(point) {
  return `${point.longitude_gcj02.toFixed(7)}:${point.latitude_gcj02.toFixed(7)}`;
}

function isFarEnough(candidate, existingPoints, minDistanceDegrees) {
  if (!Array.isArray(existingPoints) || existingPoints.length === 0) {
    return true;
  }

  const minimumDistanceSquared = minDistanceDegrees * minDistanceDegrees;
  return existingPoints.every(
    (point) => pointDistanceSquared(candidate, point) > minimumDistanceSquared
  );
}

function buildBoundaryFallbackPoints(boundary, count, existingPoints = [], preferredCenter = null) {
  if (!count || count <= 0) {
    return [];
  }

  const outerRing = pickLargestOuterRing(boundary);
  if (outerRing.length < 3) {
    return [];
  }

  const bbox = buildRingBBox(outerRing);
  const spanLng = Math.max(bbox.maxLng - bbox.minLng, 0.00012);
  const spanLat = Math.max(bbox.maxLat - bbox.minLat, 0.00012);
  const baseMinDistance =
    Math.min(spanLng, spanLat) / Math.max(Math.sqrt(count + existingPoints.length) * 3.6, 10);
  const paddingLng = Math.min(spanLng * 0.1, spanLng / 4);
  const paddingLat = Math.min(spanLat * 0.1, spanLat / 4);
  const minLng = bbox.minLng + paddingLng;
  const maxLng = bbox.maxLng - paddingLng;
  const minLat = bbox.minLat + paddingLat;
  const maxLat = bbox.maxLat - paddingLat;
  const seen = new Set();
  const candidates = [];
  const center = preferredCenter || {
    longitude_gcj02: (bbox.minLng + bbox.maxLng) / 2,
    latitude_gcj02: (bbox.minLat + bbox.maxLat) / 2
  };

  for (let density = 1; density <= 6 && candidates.length < count * 3; density += 1) {
    const targetCandidateCount = Math.max(count * (density + 2), 9);
    const cols = Math.max(2, Math.ceil(Math.sqrt(targetCandidateCount)));
    const rows = Math.max(2, Math.ceil(targetCandidateCount / cols));

    for (let rowIndex = 0; rowIndex < rows; rowIndex += 1) {
      for (let colIndex = 0; colIndex < cols; colIndex += 1) {
        const longitude_gcj02 =
          cols === 1
            ? (minLng + maxLng) / 2
            : minLng + ((maxLng - minLng) * (colIndex + 0.5)) / cols;
        const latitude_gcj02 =
          rows === 1
            ? (minLat + maxLat) / 2
            : maxLat - ((maxLat - minLat) * (rowIndex + 0.5)) / rows;
        const candidate = {
          longitude_gcj02,
          latitude_gcj02
        };
        const candidateKey = buildPointKey(candidate);
        if (seen.has(candidateKey)) {
          continue;
        }
        if (!isPointInsideBoundary(candidate, boundary)) {
          continue;
        }

        seen.add(candidateKey);
        candidates.push(candidate);
      }
    }
  }

  candidates.sort((left, right) => {
    const rowDelta = right.latitude_gcj02 - left.latitude_gcj02;
    if (Math.abs(rowDelta) > 0.0000005) {
      return rowDelta;
    }
    const colDelta = left.longitude_gcj02 - right.longitude_gcj02;
    if (Math.abs(colDelta) > 0.0000005) {
      return colDelta;
    }
    return pointDistanceSquared(left, center) - pointDistanceSquared(right, center);
  });

  const selected = [];
  for (const candidate of candidates) {
    if (!isFarEnough(candidate, [...existingPoints, ...selected], baseMinDistance)) {
      continue;
    }
    selected.push(candidate);
    if (selected.length >= count) {
      return selected;
    }
  }

  for (const candidate of candidates) {
    const candidateKey = buildPointKey(candidate);
    if (
      selected.some((point) => buildPointKey(point) === candidateKey)
    ) {
      continue;
    }
    selected.push(candidate);
    if (selected.length >= count) {
      return selected;
    }
  }

  return selected.slice(0, count);
}

function buildRadialFallbackPoints(centerPoint, count, existingPoints = []) {
  if (!centerPoint || count <= 0) {
    return [];
  }

  if (count === 1 && existingPoints.length === 0) {
    return [centerPoint];
  }

  const fallbackPoints = [];
  const usedPoints = [...existingPoints];
  const baseRadiusLng = 0.00012;
  const baseRadiusLat = 0.000095;

  for (let ringIndex = 1; fallbackPoints.length < count; ringIndex += 1) {
    const pointsOnRing = Math.max(ringIndex * 6, 6);
    for (
      let pointIndex = 0;
      pointIndex < pointsOnRing && fallbackPoints.length < count;
      pointIndex += 1
    ) {
      const angle = (-Math.PI / 2) + (Math.PI * 2 * pointIndex) / pointsOnRing;
      const candidate = {
        longitude_gcj02:
          centerPoint.longitude_gcj02 + Math.cos(angle) * baseRadiusLng * ringIndex,
        latitude_gcj02:
          centerPoint.latitude_gcj02 + Math.sin(angle) * baseRadiusLat * ringIndex
      };
      if (!isFarEnough(candidate, [...usedPoints, ...fallbackPoints], baseRadiusLat * 0.75)) {
        continue;
      }
      fallbackPoints.push(candidate);
    }
  }

  return fallbackPoints;
}

function createDraftPointMap(draftPoints) {
  const entries = Array.isArray(draftPoints) ? draftPoints : [];
  return new Map(
    entries
      .filter((draftPoint) => typeof draftPoint?.building_id === "string" && draftPoint.building_id)
      .map((draftPoint) => [draftPoint.building_id, draftPoint])
  );
}

function buildDraftOnlyProjectBuildings(sortedBuildings, draftPoints) {
  const knownBuildingIds = new Set(
    sortedBuildings
      .map((building) => building?.building_id)
      .filter((buildingId) => typeof buildingId === "string" && buildingId)
  );
  const nextSortOrderBase =
    sortedBuildings.reduce((maximum, building) => {
      const sortOrder = Number(building?.sort_order);
      return Number.isFinite(sortOrder) ? Math.max(maximum, sortOrder) : maximum;
    }, -1) + 1;

  return (Array.isArray(draftPoints) ? draftPoints : [])
    .filter((draftPoint) => {
      const buildingId =
        typeof draftPoint?.building_id === "string" ? draftPoint.building_id : "";
      return buildingId && !knownBuildingIds.has(buildingId);
    })
    .map((draftPoint, index) => ({
      building_id: draftPoint.building_id,
      building_name: normalizeBuildingName(draftPoint.building_name),
      is_new: Boolean(draftPoint.isNew),
      point_latitude_gcj02: normalizeCoordinate(draftPoint.latitude_gcj02),
      point_longitude_gcj02: normalizeCoordinate(draftPoint.longitude_gcj02),
      point_source: draftPoint?.point_source || null,
      sort_order: nextSortOrderBase + index,
      uses_fallback: Boolean(draftPoint.uses_fallback)
    }));
}

export function getSortedProjectBuildings(project) {
  return (Array.isArray(project?.buildings) ? project.buildings : [])
    .filter(Boolean)
    .slice()
    .sort((left, right) => {
      const sortOrderDelta =
        Number(left?.sort_order || 0) - Number(right?.sort_order || 0);
      if (sortOrderDelta !== 0) {
        return sortOrderDelta;
      }
      return String(left?.building_name || "").localeCompare(
        String(right?.building_name || ""),
        "zh-CN"
      );
    });
}

export function resolveProjectBuildingPoints(project, { draftPoints = null } = {}) {
  const sortedBuildings = getSortedProjectBuildings(project);
  const buildingEntries = [
    ...sortedBuildings,
    ...buildDraftOnlyProjectBuildings(sortedBuildings, draftPoints)
  ];
  if (buildingEntries.length === 0) {
    return [];
  }

  const draftPointMap = createDraftPointMap(draftPoints);
  const resolvedEntries = new Map();
  const missingBuildings = [];
  const existingPoints = [];

  buildingEntries.forEach((building) => {
    const draftPoint = draftPointMap.get(building.building_id);
    const longitude_gcj02 = normalizeCoordinate(
      draftPoint?.longitude_gcj02 ?? building?.point_longitude_gcj02
    );
    const latitude_gcj02 = normalizeCoordinate(
      draftPoint?.latitude_gcj02 ?? building?.point_latitude_gcj02
    );
    const building_name =
      normalizeBuildingName(draftPoint?.building_name) ??
      normalizeBuildingName(building?.building_name);

    if (isFiniteCoordinate(longitude_gcj02) && isFiniteCoordinate(latitude_gcj02)) {
      const resolvedEntry = {
        ...building,
        building_name,
        point_latitude_gcj02: latitude_gcj02,
        point_longitude_gcj02: longitude_gcj02,
        uses_fallback: false
      };
      resolvedEntries.set(building.building_id, resolvedEntry);
      existingPoints.push({
        longitude_gcj02,
        latitude_gcj02
      });
      return;
    }

    missingBuildings.push(building);
  });

  if (missingBuildings.length === 0) {
    return buildingEntries
      .map((building) => resolvedEntries.get(building.building_id))
      .filter(Boolean);
  }

  const projectPoint = normalizeProjectPoint(project);
  const boundary = resolveProjectBoundary(project);
  const radialFallbacks = projectPoint
    ? buildRadialFallbackPoints(projectPoint, missingBuildings.length, existingPoints)
    : [];
  const boundaryFallbacks =
    radialFallbacks.length < missingBuildings.length
      ? buildBoundaryFallbackPoints(
          boundary,
          missingBuildings.length - radialFallbacks.length,
          [...existingPoints, ...radialFallbacks],
          projectPoint
        )
      : [];
  const fallbackPoints = [...radialFallbacks, ...boundaryFallbacks];

  missingBuildings.forEach((building, index) => {
    const fallbackPoint = fallbackPoints[index];
    if (!fallbackPoint) {
      return;
    }

    resolvedEntries.set(building.building_id, {
      ...building,
      building_name: normalizeBuildingName(draftPointMap.get(building.building_id)?.building_name)
        ?? normalizeBuildingName(building?.building_name),
      point_latitude_gcj02: fallbackPoint.latitude_gcj02,
      point_longitude_gcj02: fallbackPoint.longitude_gcj02,
      uses_fallback: true
    });
  });

  return buildingEntries
    .map((building) => resolvedEntries.get(building.building_id))
    .filter(Boolean);
}

export function buildProjectBuildingPointDrafts(project) {
  return resolveProjectBuildingPoints(project).map((building) => ({
    building_id: building.building_id,
    building_name: building.building_name || null,
    dirty: false,
    isNew: false,
    latitude_gcj02: building.point_latitude_gcj02,
    longitude_gcj02: building.point_longitude_gcj02,
    original_building_name: building.building_name || null,
    original_latitude_gcj02: building.point_latitude_gcj02,
    original_longitude_gcj02: building.point_longitude_gcj02,
    uses_fallback: Boolean(building.uses_fallback)
  }));
}

export function buildProjectBuildingPointDraftSeed(project, { draftPoints = null } = {}) {
  const resolvedBuildings = resolveProjectBuildingPoints(project, { draftPoints });
  const existingPoints = resolvedBuildings
    .map((building) => ({
      latitude_gcj02: normalizeCoordinate(building?.point_latitude_gcj02),
      longitude_gcj02: normalizeCoordinate(building?.point_longitude_gcj02)
    }))
    .filter(
      (point) =>
        isFiniteCoordinate(point.longitude_gcj02) && isFiniteCoordinate(point.latitude_gcj02)
    );
  const projectPoint = normalizeProjectPoint(project);
  const boundary = resolveProjectBoundary(project);
  const radialFallback = projectPoint
    ? buildRadialFallbackPoints(projectPoint, 1, existingPoints)[0]
    : null;
  const boundaryFallback = radialFallback
    ? null
    : buildBoundaryFallbackPoints(boundary, 1, existingPoints, projectPoint)[0];
  const seedPoint = radialFallback || boundaryFallback || projectPoint;

  if (!seedPoint) {
    return null;
  }

  return {
    latitude_gcj02: seedPoint.latitude_gcj02,
    longitude_gcj02: seedPoint.longitude_gcj02,
    uses_fallback: seedPoint !== projectPoint
  };
}

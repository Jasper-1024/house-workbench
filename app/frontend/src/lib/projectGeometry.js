function isFiniteCoordinate(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function normalizeBoundaryPoint(point) {
  const lng = Number(point?.lng);
  const lat = Number(point?.lat);
  if (!isFiniteCoordinate(lng) || !isFiniteCoordinate(lat)) {
    return null;
  }

  return { lng, lat };
}

function normalizeBoundaryCoordinatePair(point) {
  if (!Array.isArray(point) || point.length < 2) {
    return null;
  }

  const lng = Number(point[0]);
  const lat = Number(point[1]);
  if (!isFiniteCoordinate(lng) || !isFiniteCoordinate(lat)) {
    return null;
  }

  return { lng, lat };
}

function normalizeBoundaryRing(ring) {
  if (!Array.isArray(ring)) {
    return [];
  }

  return ring
    .map((point) =>
      Array.isArray(point)
        ? normalizeBoundaryCoordinatePair(point)
        : normalizeBoundaryPoint(point)
    )
    .filter(Boolean);
}

function normalizeBoundaryPolygon(polygon) {
  if (!Array.isArray(polygon)) {
    return [];
  }

  return polygon
    .map((ring) => normalizeBoundaryRing(ring))
    .filter((ring) => ring.length >= 3);
}

function cloneJson(value) {
  return value ? JSON.parse(JSON.stringify(value)) : value;
}

function normalizeBoundaryDraftPartCoordinates(partCoordinates) {
  const polygon = normalizeBoundaryPolygon(partCoordinates);
  return polygon.length > 0
    ? polygon.map((ring) => ring.map((point) => [point.lng, point.lat]))
    : [];
}

function normalizeBoundaryDraftPolygons(boundaryDraft) {
  const geometry = boundaryDraft?.geometry_gcj02 || boundaryDraft;
  if (!geometry || typeof geometry !== "object") {
    return [];
  }

  if (geometry.type === "Polygon" && Array.isArray(geometry.coordinates)) {
    const polygon = normalizeBoundaryDraftPartCoordinates(geometry.coordinates);
    return polygon.length > 0 ? [polygon] : [];
  }

  if (geometry.type === "MultiPolygon" && Array.isArray(geometry.coordinates)) {
    return geometry.coordinates
      .map((polygon) => normalizeBoundaryDraftPartCoordinates(polygon))
      .filter((polygon) => polygon.length > 0);
  }

  if (Array.isArray(geometry.parts) && geometry.parts.length > 0) {
    return geometry.parts
      .map((part) =>
        normalizeBoundaryDraftPartCoordinates(
          Array.isArray(part?.rings)
            ? part.rings.map((ring) => ring?.points)
            : []
        )
      )
      .filter((polygon) => polygon.length > 0);
  }

  if (Array.isArray(geometry.points)) {
    const polygon = normalizeBoundaryDraftPartCoordinates([geometry.points]);
    return polygon.length > 0 ? [polygon] : [];
  }

  return [];
}

function buildBoundaryDraftFromPolygons(polygons, coordinateSystem = "gcj02") {
  if (!Array.isArray(polygons) || polygons.length === 0) {
    return null;
  }

  if (polygons.length === 1) {
    return {
      type: "Polygon",
      coordinate_system: coordinateSystem,
      coordinates: cloneJson(polygons[0])
    };
  }

  return {
    type: "MultiPolygon",
    coordinate_system: coordinateSystem,
    coordinates: cloneJson(polygons)
  };
}

function isPointOnSegment(point, start, end) {
  const epsilon = 1e-9;
  const squaredLength =
    (end.lng - start.lng) * (end.lng - start.lng) +
    (end.lat - start.lat) * (end.lat - start.lat);
  if (squaredLength <= epsilon) {
    return (
      Math.abs(point.lng - start.lng) <= epsilon &&
      Math.abs(point.lat - start.lat) <= epsilon
    );
  }

  const cross =
    (point.lat - start.lat) * (end.lng - start.lng) -
    (point.lng - start.lng) * (end.lat - start.lat);
  if (Math.abs(cross) > epsilon) {
    return false;
  }

  const dot =
    (point.lng - start.lng) * (end.lng - start.lng) +
    (point.lat - start.lat) * (end.lat - start.lat);
  if (dot < -epsilon) {
    return false;
  }
  return dot <= squaredLength + epsilon;
}

export function getRenderableBoundaryPolygons(boundary) {
  const geometry = boundary?.geometry_gcj02;
  if (!geometry || typeof geometry !== "object") {
    return [];
  }

  if (Array.isArray(geometry.parts) && geometry.parts.length > 0) {
    return geometry.parts
      .map((part) =>
        normalizeBoundaryPolygon(
          Array.isArray(part?.rings)
            ? part.rings.map((ring) => ring?.points)
            : []
        )
      )
      .filter((polygon) => polygon.length > 0);
  }

  if (geometry.type === "Polygon" && Array.isArray(geometry.coordinates)) {
    const polygon = normalizeBoundaryPolygon(geometry.coordinates);
    return polygon.length > 0 ? [polygon] : [];
  }

  if (geometry.type === "MultiPolygon" && Array.isArray(geometry.coordinates)) {
    return geometry.coordinates
      .map((polygon) => normalizeBoundaryPolygon(polygon))
      .filter((polygon) => polygon.length > 0);
  }

  if (!Array.isArray(geometry.points)) {
    return [];
  }

  const ring = geometry.points.map(normalizeBoundaryPoint).filter(Boolean);
  return ring.length >= 3 ? [[ring]] : [];
}

export function cloneBoundaryDraft(boundaryDraft) {
  return boundaryDraft ? cloneJson(boundaryDraft) : null;
}

export function buildBoundaryDraftFromBoundary(boundaryLike) {
  const geometry = boundaryLike?.geometry_gcj02 || boundaryLike;
  const polygons = normalizeBoundaryDraftPolygons(geometry);
  const coordinateSystem =
    typeof geometry?.coordinate_system === "string" && geometry.coordinate_system
      ? geometry.coordinate_system
      : "gcj02";
  return buildBoundaryDraftFromPolygons(polygons, coordinateSystem);
}

export function getBoundaryDraftPartCount(boundaryLike) {
  return normalizeBoundaryDraftPolygons(boundaryLike).length;
}

export function appendBoundaryDraftPart(boundaryDraft, nextPartCoordinates, coordinateSystem = "gcj02") {
  const polygons = normalizeBoundaryDraftPolygons(boundaryDraft);
  const nextPolygon = normalizeBoundaryDraftPartCoordinates(nextPartCoordinates);
  if (nextPolygon.length === 0) {
    return cloneBoundaryDraft(boundaryDraft);
  }

  return buildBoundaryDraftFromPolygons(
    [...polygons, nextPolygon],
    boundaryDraft?.coordinate_system || coordinateSystem
  );
}

export function updateBoundaryDraftPart(boundaryDraft, partIndex, nextPartCoordinates) {
  const polygons = normalizeBoundaryDraftPolygons(boundaryDraft);
  const nextPolygon = normalizeBoundaryDraftPartCoordinates(nextPartCoordinates);
  if (
    partIndex < 0 ||
    partIndex >= polygons.length ||
    nextPolygon.length === 0
  ) {
    return cloneBoundaryDraft(boundaryDraft);
  }

  const nextPolygons = polygons.map((polygon, index) =>
    index === partIndex ? nextPolygon : polygon
  );
  return buildBoundaryDraftFromPolygons(
    nextPolygons,
    boundaryDraft?.coordinate_system || "gcj02"
  );
}

export function removeBoundaryDraftPart(boundaryDraft, partIndex) {
  const polygons = normalizeBoundaryDraftPolygons(boundaryDraft);
  if (partIndex < 0 || partIndex >= polygons.length) {
    return cloneBoundaryDraft(boundaryDraft);
  }

  const nextPolygons = polygons.filter((_, index) => index !== partIndex);
  return buildBoundaryDraftFromPolygons(
    nextPolygons,
    boundaryDraft?.coordinate_system || "gcj02"
  );
}

export function translateBoundaryDraftPart(boundaryDraft, partIndex, deltaLng, deltaLat) {
  const polygons = normalizeBoundaryDraftPolygons(boundaryDraft);
  if (
    partIndex < 0 ||
    partIndex >= polygons.length ||
    !isFiniteCoordinate(deltaLng) ||
    !isFiniteCoordinate(deltaLat)
  ) {
    return cloneBoundaryDraft(boundaryDraft);
  }

  const nextPolygons = polygons.map((polygon, index) =>
    index === partIndex
      ? polygon.map((ring) =>
          ring.map(([lng, lat]) => [lng + deltaLng, lat + deltaLat])
        )
      : polygon
  );
  return buildBoundaryDraftFromPolygons(
    nextPolygons,
    boundaryDraft?.coordinate_system || "gcj02"
  );
}

export function getRenderableBoundaryPoints(boundary) {
  const polygons = getRenderableBoundaryPolygons(boundary);
  if (polygons.length === 0) {
    return [];
  }

  return polygons[0][0] || [];
}

export function hasRenderableBoundary(boundary) {
  return getRenderableBoundaryPolygons(boundary).some(
    (polygon) => Array.isArray(polygon[0]) && polygon[0].length >= 3
  );
}

export function getRenderableBoundaryPointCount(boundary) {
  return getRenderableBoundaryPolygons(boundary).reduce(
    (sum, polygon) =>
      sum +
      polygon.reduce((ringSum, ring) => ringSum + ring.length, 0),
    0
  );
}

export function isPointInsideBoundary(point, boundary) {
  const longitude = Number(point?.longitude_gcj02);
  const latitude = Number(point?.latitude_gcj02);
  if (!isFiniteCoordinate(longitude) || !isFiniteCoordinate(latitude)) {
    return false;
  }

  const polygons = getRenderableBoundaryPolygons(boundary);
  if (polygons.length === 0) {
    return false;
  }

  const targetPoint = {
    lng: longitude,
    lat: latitude
  };

  for (const polygon of polygons) {
    const polygonPoints = polygon[0] || [];
    if (polygonPoints.length < 3) {
      continue;
    }

    let inside = false;
    for (let index = 0; index < polygonPoints.length; index += 1) {
      const current = polygonPoints[index];
      const previous = polygonPoints[(index + polygonPoints.length - 1) % polygonPoints.length];

      if (isPointOnSegment(targetPoint, previous, current)) {
        return true;
      }

      const intersects =
        current.lat > targetPoint.lat !== previous.lat > targetPoint.lat &&
        targetPoint.lng <
          ((previous.lng - current.lng) * (targetPoint.lat - current.lat)) /
            (previous.lat - current.lat) +
            current.lng;

      if (intersects) {
        inside = !inside;
      }
    }

    if (inside) {
      return true;
    }
  }

  return false;
}

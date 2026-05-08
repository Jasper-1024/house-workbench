import boundaryCollection from "../data/tianjinUrbanDistrictBoundaries.json";

const featureByDistrictName = new Map(
  boundaryCollection.features.map((feature) => [
    feature?.properties?.name,
    feature
  ])
);

export const SUPPORTED_DISTRICT_BOUNDARY_NAMES = Object.freeze(
  Array.from(featureByDistrictName.keys()).filter(Boolean)
);

export function getDistrictBoundaryFeature(districtName) {
  if (!districtName || districtName === "all") {
    return null;
  }

  return featureByDistrictName.get(districtName) ?? null;
}

function isFiniteCoordinate(value) {
  return typeof value === "number" && Number.isFinite(value);
}

function isPointOnSegment(point, start, end) {
  const cross =
    (point.lat - start[1]) * (end[0] - start[0]) -
    (point.lng - start[0]) * (end[1] - start[1]);
  if (Math.abs(cross) > 1e-10) {
    return false;
  }

  const dot =
    (point.lng - start[0]) * (end[0] - start[0]) +
    (point.lat - start[1]) * (end[1] - start[1]);
  if (dot < 0) {
    return false;
  }

  const squaredLength =
    (end[0] - start[0]) * (end[0] - start[0]) +
    (end[1] - start[1]) * (end[1] - start[1]);
  return dot <= squaredLength;
}

function isPointInsideRing(point, ringCoordinates) {
  if (!Array.isArray(ringCoordinates) || ringCoordinates.length < 3) {
    return false;
  }

  let inside = false;
  for (let index = 0; index < ringCoordinates.length; index += 1) {
    const current = ringCoordinates[index];
    const previous =
      ringCoordinates[(index + ringCoordinates.length - 1) % ringCoordinates.length];
    if (
      !Array.isArray(current) ||
      !Array.isArray(previous) ||
      !isFiniteCoordinate(current[0]) ||
      !isFiniteCoordinate(current[1]) ||
      !isFiniteCoordinate(previous[0]) ||
      !isFiniteCoordinate(previous[1])
    ) {
      continue;
    }

    if (isPointOnSegment(point, previous, current)) {
      return true;
    }

    const intersects =
      current[1] > point.lat !== previous[1] > point.lat &&
      point.lng <
        ((previous[0] - current[0]) * (point.lat - current[1])) /
          (previous[1] - current[1]) +
          current[0];
    if (intersects) {
      inside = !inside;
    }
  }

  return inside;
}

function isPointInsidePolygon(point, polygonCoordinates) {
  if (!Array.isArray(polygonCoordinates) || polygonCoordinates.length === 0) {
    return false;
  }

  const [outerRing, ...innerRings] = polygonCoordinates;
  if (!isPointInsideRing(point, outerRing)) {
    return false;
  }

  return !innerRings.some((ringCoordinates) => isPointInsideRing(point, ringCoordinates));
}

export function inferDistrictBoundaryNameByPoint(point) {
  const longitude = Number(point?.longitude_gcj02);
  const latitude = Number(point?.latitude_gcj02);
  if (!isFiniteCoordinate(longitude) || !isFiniteCoordinate(latitude)) {
    return null;
  }

  const targetPoint = {
    lng: longitude,
    lat: latitude
  };

  for (const [districtName, feature] of featureByDistrictName.entries()) {
    const geometry = feature?.geometry;
    if (!districtName || !geometry) {
      continue;
    }

    if (geometry.type === "Polygon") {
      if (isPointInsidePolygon(targetPoint, geometry.coordinates)) {
        return districtName;
      }
      continue;
    }

    if (
      geometry.type === "MultiPolygon" &&
      Array.isArray(geometry.coordinates) &&
      geometry.coordinates.some((polygonCoordinates) =>
        isPointInsidePolygon(targetPoint, polygonCoordinates)
      )
    ) {
      return districtName;
    }
  }

  return null;
}

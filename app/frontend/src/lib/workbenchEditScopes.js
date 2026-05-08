export const EDIT_SCOPE_PROJECT = "project";
export const EDIT_SCOPE_FLOORPLAN_SUMMARY = "floorplan-summary";
export const EDIT_SCOPE_FLOORPLAN_DETAIL = "floorplan-detail";
export const EDIT_SCOPE_BUILDING_SALES = "building-sales";

export function normalizeEditScope(scope) {
  if (!scope) {
    return null;
  }

  if (
    scope === EDIT_SCOPE_PROJECT ||
    scope === EDIT_SCOPE_FLOORPLAN_SUMMARY ||
    scope === EDIT_SCOPE_FLOORPLAN_DETAIL ||
    scope === EDIT_SCOPE_BUILDING_SALES
  ) {
    return scope;
  }

  return null;
}

export function isProjectEditScope(scope) {
  return scope === EDIT_SCOPE_PROJECT;
}

export function isFloorplanEditScope(scope) {
  return (
    scope === EDIT_SCOPE_FLOORPLAN_SUMMARY ||
    scope === EDIT_SCOPE_FLOORPLAN_DETAIL
  );
}

export function isBuildingSalesEditScope(scope) {
  return scope === EDIT_SCOPE_BUILDING_SALES;
}

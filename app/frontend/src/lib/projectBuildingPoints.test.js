import { describe, expect, it } from "vitest";
import {
  buildProjectBuildingPointDraftSeed,
  resolveProjectBuildingPoints
} from "./projectBuildingPoints.js";

describe("projectBuildingPoints", () => {
  it("places fallback building points near the project point before using the boundary", () => {
    const project = {
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.3,
      latitude_gcj02: 39.2,
      boundary: {
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 5,
          closed: true,
          points: [
            { lng: 117.295, lat: 39.195 },
            { lng: 117.305, lat: 39.195 },
            { lng: 117.305, lat: 39.205 },
            { lng: 117.295, lat: 39.205 },
            { lng: 117.295, lat: 39.195 }
          ]
        }
      },
      buildings: [
        {
          building_id: "building-1",
          building_name: "1#",
          point_longitude_gcj02: null,
          point_latitude_gcj02: null,
          sort_order: 0
        },
        {
          building_id: "building-2",
          building_name: "2#",
          point_longitude_gcj02: null,
          point_latitude_gcj02: null,
          sort_order: 1
        }
      ]
    };

    const buildings = resolveProjectBuildingPoints(project);

    expect(buildings).toHaveLength(2);
    expect(buildings.every((building) => building.uses_fallback)).toBe(true);
    expect(
      buildings.every(
        (building) => !(building.point_longitude_gcj02 === 0 && building.point_latitude_gcj02 === 0)
      )
    ).toBe(true);
    expect(
      buildings.every(
        (building) =>
          Math.abs(building.point_longitude_gcj02 - 117.3) <= 0.00036 &&
          Math.abs(building.point_latitude_gcj02 - 39.2) <= 0.0003
      )
    ).toBe(true);
  });

  it("seeds new manual building points near the project point when it exists", () => {
    const project = {
      project_id: "project-1",
      display_name: "项目一",
      longitude_gcj02: 117.3,
      latitude_gcj02: 39.2,
      boundary: {
        geometry_gcj02: {
          coordinate_system: "gcj02",
          point_count: 5,
          closed: true,
          points: [
            { lng: 117.295, lat: 39.195 },
            { lng: 117.305, lat: 39.195 },
            { lng: 117.305, lat: 39.205 },
            { lng: 117.295, lat: 39.205 },
            { lng: 117.295, lat: 39.195 }
          ]
        }
      },
      buildings: [
        {
          building_id: "building-1",
          building_name: "1#",
          sort_order: 0
        }
      ]
    };

    const seed = buildProjectBuildingPointDraftSeed(project);

    expect(seed).toEqual(
      expect.objectContaining({
        latitude_gcj02: expect.any(Number),
        longitude_gcj02: expect.any(Number),
        uses_fallback: true
      })
    );
    expect(Math.abs(seed.longitude_gcj02 - 117.3)).toBeLessThanOrEqual(0.00024);
    expect(Math.abs(seed.latitude_gcj02 - 39.2)).toBeLessThanOrEqual(0.0002);
  });
});

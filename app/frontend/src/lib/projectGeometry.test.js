import { describe, expect, it } from "vitest";
import {
  appendBoundaryDraftPart,
  buildBoundaryDraftFromBoundary,
  getRenderableBoundaryPointCount,
  getRenderableBoundaryPolygons,
  hasRenderableBoundary,
  isPointInsideBoundary,
  removeBoundaryDraftPart,
  translateBoundaryDraftPart,
  updateBoundaryDraftPart
} from "./projectGeometry.js";

const boundary = {
  geometry_gcj02: {
    points: [
      { lng: 117.2, lat: 39.1 },
      { lng: 117.21, lat: 39.1 },
      { lng: 117.21, lat: 39.11 },
      { lng: 117.2, lat: 39.11 },
      { lng: 117.2, lat: 39.1 }
    ]
  }
};

describe("projectGeometry", () => {
  it("detects renderable project boundaries", () => {
    expect(hasRenderableBoundary(boundary)).toBe(true);
    expect(getRenderableBoundaryPointCount(boundary)).toBe(5);
    expect(hasRenderableBoundary(null)).toBe(false);
  });

  it("treats inside and edge points as inside the project boundary", () => {
    expect(
      isPointInsideBoundary(
        {
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        },
        boundary
      )
    ).toBe(true);

    expect(
      isPointInsideBoundary(
        {
          longitude_gcj02: 117.2,
          latitude_gcj02: 39.105
        },
        boundary
      )
    ).toBe(true);
  });

  it("returns false for outside or invalid points", () => {
    expect(
      isPointInsideBoundary(
        {
          longitude_gcj02: 117.25,
          latitude_gcj02: 39.15
        },
        boundary
      )
    ).toBe(false);

    expect(isPointInsideBoundary({}, boundary)).toBe(false);
    expect(
      isPointInsideBoundary(
        {
          longitude_gcj02: 117.205,
          latitude_gcj02: 39.105
        },
        null
      )
    ).toBe(false);
  });

  it("builds and edits multi-part boundary drafts", () => {
    const draft = buildBoundaryDraftFromBoundary(boundary);
    const appended = appendBoundaryDraftPart(draft, [
      [
        [117.22, 39.12],
        [117.23, 39.12],
        [117.23, 39.13],
        [117.22, 39.12]
      ]
    ]);

    expect(appended).toEqual({
      type: "MultiPolygon",
      coordinate_system: "gcj02",
      coordinates: [
        [
          [
            [117.2, 39.1],
            [117.21, 39.1],
            [117.21, 39.11],
            [117.2, 39.11],
            [117.2, 39.1]
          ]
        ],
        [
          [
            [117.22, 39.12],
            [117.23, 39.12],
            [117.23, 39.13],
            [117.22, 39.12]
          ]
        ]
      ]
    });

    const updated = updateBoundaryDraftPart(appended, 1, [
      [
        [117.24, 39.14],
        [117.25, 39.14],
        [117.25, 39.15],
        [117.24, 39.14]
      ]
    ]);

    expect(getRenderableBoundaryPolygons({ geometry_gcj02: updated })).toHaveLength(2);
    expect(updated.coordinates[1][0][0]).toEqual([117.24, 39.14]);

    const translated = translateBoundaryDraftPart(updated, 0, 0.01, 0.02);
    expect(translated.coordinates[0][0][0]).toEqual([117.21000000000001, 39.120000000000005]);

    const removed = removeBoundaryDraftPart(translated, 1);
    expect(removed).toEqual({
      type: "Polygon",
      coordinate_system: "gcj02",
      coordinates: [
        [
          [117.21000000000001, 39.120000000000005],
          [117.22, 39.120000000000005],
          [117.22, 39.13],
          [117.21000000000001, 39.13],
          [117.21000000000001, 39.120000000000005]
        ]
      ]
    });
  });
});

import { describe, expect, it } from "vitest";
import {
  buildMetroCommuteTargetDrafts,
  buildProjectMetroSummary,
  normalizeMetroCommuteTargets
} from "./projectTransitSummary.js";

describe("buildProjectMetroSummary", () => {
  it("prefers structured commute targets when they are present", () => {
    expect(
      buildProjectMetroSummary({
        metro_station_name: "顺驰桥",
        metro_walking_distance_meters: 201,
        metro_commute_targets: [
          {
            target_code: "office",
            target_label: "公司",
            commute_minutes: 26
          },
          {
            target_label: "机场",
            commute_minutes: 41
          }
        ],
        metro_commute_summary_text: "旧摘要"
      })
    ).toBe("顺驰桥 201m/公司 29min 机场 44min");
  });

  it("prefers explicit per-hub fields when they are complete", () => {
    expect(
      buildProjectMetroSummary({
        metro_station_name: "顺驰桥",
        metro_walking_distance_meters: 201,
        metro_commute_tianjin_minutes: 26,
        metro_commute_tianjinxi_minutes: 21,
        metro_commute_tianjinbei_minutes: 33,
        metro_commute_summary_text: "旧摘要"
      })
    ).toBe("顺驰桥 201m/天津 29min 天津西 24min 天津北 36min");
  });

  it("falls back to legacy structured fields when explicit per-hub fields are missing", () => {
    expect(
      buildProjectMetroSummary({
        metro_station_name: "海光寺",
        metro_walking_distance_meters: 320.7,
        metro_commute_hub_code: "TJX",
        metro_commute_minutes: 18.9
      })
    ).toBe("海光寺 320m/天津西 23min");
  });

  it("falls back to the persisted summary text when structured fields are incomplete", () => {
    expect(
      buildProjectMetroSummary({
        metro_commute_summary_text: "顺驰桥 200m/天津 28min 天津西 32min"
      })
    ).toBe("顺驰桥 200m/天津 28min 天津西 32min");
  });

  it("returns an empty string when the summary is incomplete", () => {
    expect(
      buildProjectMetroSummary({
        metro_station_name: "海光寺",
        metro_commute_hub_code: "tjx"
      })
    ).toBe("");
  });
});

describe("metro commute target helpers", () => {
  it("derives structured targets from legacy fields when needed", () => {
    expect(
      normalizeMetroCommuteTargets({
        metro_commute_tianjin_minutes: 26,
        metro_commute_tianjinxi_minutes: 21
      })
    ).toEqual([
      {
        target_code: "tj",
        target_label: "天津",
        commute_minutes: 26
      },
      {
        target_code: "tjx",
        target_label: "天津西",
        commute_minutes: 21
      }
    ]);
  });

  it("builds draft rows from the resolved structured targets", () => {
    expect(
      buildMetroCommuteTargetDrafts({
        metro_commute_hub_code: "tjx",
        metro_commute_minutes: 18
      })
    ).toEqual([
      {
        target_code: "tjx",
        target_label: "天津西",
        commute_minutes: "18"
      }
    ]);
  });
});

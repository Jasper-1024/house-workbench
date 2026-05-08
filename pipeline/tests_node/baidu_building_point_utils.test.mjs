import test from "node:test";
import assert from "node:assert/strict";

import {
  extractBuildingNumber,
  normalizeProjectAliases,
  scoreBuildingResult,
  selectBestBuildingResult,
} from "../scripts/lib/baidu_building_point_utils.mjs";

test("extractBuildingNumber handles common Tianjin building labels", () => {
  assert.equal(extractBuildingNumber("格调步庭1#"), "1");
  assert.equal(extractBuildingNumber("金地清峯上-7号楼"), "7");
  assert.equal(extractBuildingNumber("创意之城璞园-11栋"), "11");
  assert.equal(extractBuildingNumber("营销中心"), null);
});

test("selectBestBuildingResult accepts exact project + building result", () => {
  const items = [
    {
      title: "格调步庭营销中心",
      address: "天津市河东区万庆道",
      text: "格调步庭营销中心 天津市河东区万庆道",
    },
    {
      title: "格调步庭-1号楼",
      address: "天津市河东区万庆道万顺里东南侧约150米",
      text: "格调步庭-1号楼 天津市河东区万庆道万顺里东南侧约150米",
    },
  ];

  const selection = selectBestBuildingResult(items, {
    projectAliases: ["格调步庭"],
    buildingName: "格调步庭1#",
    buildingNumber: "1",
  });

  assert.equal(selection.index, 1);
  assert.equal(selection.accepted, true);
});

test("scoreBuildingResult rejects project-only and wrong-building matches", () => {
  const projectOnly = scoreBuildingResult(
    {
      title: "津铁格调罗宁花园",
      address: "天津市河东区井冈山路",
      text: "津铁格调罗宁花园 天津市河东区井冈山路",
    },
    {
      projectAliases: ["津铁格调罗宁花园"],
      buildingName: "10#",
      buildingNumber: "10",
    },
  );
  assert.equal(projectOnly.accepted, false);

  const wrongBuilding = scoreBuildingResult(
    {
      title: "创意之城璞园-1栋",
      address: "天津市河西区大沽南路1211号",
      text: "创意之城璞园-1栋 天津市河西区大沽南路1211号",
    },
    {
      projectAliases: ["创意之城璞园"],
      buildingName: "10#",
      buildingNumber: "10",
    },
  );
  assert.equal(wrongBuilding.accepted, false);
});

test("normalizeProjectAliases folds han variants and punctuation", () => {
  assert.deepEqual(
    normalizeProjectAliases(["津铁|格调蘭颂", "津铁·格调兰颂", " 津铁格调兰颂 "]),
    ["津铁格调兰颂"],
  );
});

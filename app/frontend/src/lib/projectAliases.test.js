import { describe, expect, it } from "vitest";
import {
  parseProjectAliases,
  promoteAliasToDisplayName,
  serializeProjectAliases
} from "./projectAliases.js";

describe("projectAliases", () => {
  it("parses and deduplicates comma separated alias text", () => {
    expect(parseProjectAliases("誉沁园, 誉滨园，誉沁园")).toEqual([
      "誉沁园",
      "誉滨园"
    ]);
  });

  it("serializes aliases into the stored comma-separated format", () => {
    expect(serializeProjectAliases(["誉沁园", "誉滨园", "誉沁园"])).toBe(
      "誉沁园,誉滨园"
    );
  });

  it("promotes one alias to the main display name and moves the old main name back to aliases", () => {
    expect(
      promoteAliasToDisplayName({
        displayName: "建投·誉河院",
        fangAlias: "誉沁园,誉滨园"
      }, "誉沁园")
    ).toEqual({
      displayName: "誉沁园",
      fangAlias: "誉滨园,建投·誉河院"
    });
  });
});

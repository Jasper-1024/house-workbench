import { describe, expect, it } from "vitest";

import { buildFloorplanImageItems } from "./floorplanDomain.js";

describe("buildFloorplanImageItems", () => {
  it("dedupes duplicate semantic labels while keeping distinct media types", () => {
    const imageItems = buildFloorplanImageItems({
      image_items: [
        {
          image_id: "layout-primary",
          kind: "layout",
          label: "户型图",
          media_url: "/layout-primary.png"
        },
        {
          image_id: "layout-secondary",
          kind: "layout",
          label: "户型图",
          media_url: "/layout-secondary.png"
        },
        {
          image_id: "review-primary",
          kind: "review",
          label: "评测图",
          media_url: "/review-primary.png"
        },
        {
          image_id: "vent-primary",
          kind: "ventilation",
          label: "通风测评",
          media_url: "/vent-primary.png"
        }
      ]
    });

    expect(imageItems.map((item) => item.label)).toEqual(["户型图", "评测图", "通风测评"]);
    expect(imageItems.map((item) => item.src)).toEqual([
      "/layout-primary.png",
      "/review-primary.png",
      "/vent-primary.png"
    ]);
  });
});

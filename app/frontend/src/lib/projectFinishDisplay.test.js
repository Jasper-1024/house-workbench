import { describe, expect, it } from "vitest";
import { formatProjectFinishDisplay } from "./projectFinishDisplay.js";

describe("formatProjectFinishDisplay", () => {
  it("prefers finish_date year-month when available", () => {
    expect(
      formatProjectFinishDisplay({
        finish_date: "2027-06-30",
        finish_year: 2027
      })
    ).toBe("2027.06");

    expect(
      formatProjectFinishDisplay(
        {
          finish_date: "2027-06-30",
          finish_year: 2027
        },
        "交付"
      )
    ).toBe("2027.06 交付");
  });

  it("falls back to finish_year when finish_date is unavailable", () => {
    expect(
      formatProjectFinishDisplay({
        finish_year: 2028
      })
    ).toBe("2028");

    expect(
      formatProjectFinishDisplay(
        {
          finish_year: 2028
        },
        "交付"
      )
    ).toBe("2028 交付");
  });
});


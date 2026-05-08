import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";
import { resetWorkbenchTestState } from "./workbenchTestState.js";

afterEach(() => {
  cleanup();
  resetWorkbenchTestState();
});

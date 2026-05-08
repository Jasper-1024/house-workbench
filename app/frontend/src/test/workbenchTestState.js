import { clearEditLeaseSession } from "../lib/editLeaseSession.js";
import { clearWorkbenchSessionState } from "../lib/workbenchSessionState.js";

export function resetWorkbenchTestState() {
  clearWorkbenchSessionState();
  clearEditLeaseSession();
  if (typeof window !== "undefined" && window.sessionStorage) {
    window.sessionStorage.clear();
  }
}

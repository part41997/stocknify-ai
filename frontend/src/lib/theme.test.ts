import { describe, expect, it } from "vitest";

import { THEME_BOOTSTRAP_SCRIPT, THEME_STORAGE_KEY } from "./theme";

describe("theme helpers", () => {
  it("bootstraps from the stored theme key", () => {
    expect(THEME_STORAGE_KEY).toBe("stocknify.theme");
    expect(THEME_BOOTSTRAP_SCRIPT).toContain(THEME_STORAGE_KEY);
    expect(THEME_BOOTSTRAP_SCRIPT).toContain("light");
  });
});

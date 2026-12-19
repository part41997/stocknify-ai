import { describe, expect, it } from "vitest";

import { apiBaseUrl, resolveApiUrl } from "./auth";

describe("auth helpers", () => {
  it("defaults the browser API to the same-origin proxy", () => {
    expect(apiBaseUrl()).toBe("/api/v1");
  });

  it("builds relative API paths", () => {
    expect(resolveApiUrl("/auth/login")).toBe("/api/v1/auth/login");
  });
});

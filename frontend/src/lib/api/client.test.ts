import { describe, expect, it } from "vitest";

import { ApiError } from "./client";

describe("ApiError", () => {
  it("keeps status and machine-readable code", () => {
    const error = new ApiError("Authentication required.", 401, "unauthenticated");
    expect(error.status).toBe(401);
    expect(error.code).toBe("unauthenticated");
    expect(error.message).toBe("Authentication required.");
  });
});

import { AxiosError, AxiosHeaders } from "axios";
import { describe, expect, it } from "vitest";
import { apiErrorMessage } from "./client";

function axiosError(status: number, data: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() };
  return new AxiosError("failed", "ERR", config, undefined, {
    status,
    statusText: "",
    headers: {},
    config,
    data,
  });
}

describe("apiErrorMessage", () => {
  it("prefers the server detail", () => {
    expect(apiErrorMessage(axiosError(503, { detail: "AI features are not configured." }))).toBe(
      "AI features are not configured.",
    );
  });

  it("falls back to the first field error", () => {
    expect(apiErrorMessage(axiosError(400, { email: ["Enter a valid email."] }))).toBe("Enter a valid email.");
  });

  it("uses the fallback for unknown errors", () => {
    expect(apiErrorMessage(new Error("network"), "Try again.")).toBe("Try again.");
    expect(apiErrorMessage(axiosError(500, "<html>"), "Try again.")).toBe("Try again.");
  });
});

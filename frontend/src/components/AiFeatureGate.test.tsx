import { screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aiApi } from "../api/ai";
import { renderWithClient } from "../test/utils";
import AiFeatureGate from "./AiFeatureGate";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AiFeatureGate", () => {
  it("hides AI controls when the server has no key", async () => {
    vi.spyOn(aiApi, "status").mockResolvedValue({ data: { enabled: false, model: "m" } } as never);
    renderWithClient(<AiFeatureGate><button>Generate</button></AiFeatureGate>);
    await vi.waitFor(() => { expect(aiApi.status).toHaveBeenCalled(); });
    expect(screen.queryByRole("button", { name: "Generate" })).not.toBeInTheDocument();
  });

  it("shows AI controls when the key is configured", async () => {
    vi.spyOn(aiApi, "status").mockResolvedValue({ data: { enabled: true, model: "m" } } as never);
    renderWithClient(<AiFeatureGate><button>Generate</button></AiFeatureGate>);
    expect(await screen.findByRole("button", { name: "Generate" })).toBeInTheDocument();
  });
});

import type { ReactNode } from "react";
import { useAiEnabled } from "../hooks/useAi";

/** Renders children only when the server has an Anthropic key configured. */
export default function AiFeatureGate({ children }: { children: ReactNode }) {
  return useAiEnabled() ? children : null;
}

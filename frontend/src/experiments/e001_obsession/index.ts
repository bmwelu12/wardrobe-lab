import type { ComponentType } from "react";
import { FindingsPage } from "./FindingsPage";

/** Experiment 001 — Can you quantify an obsession? (EXPERIMENTS.md). */
export const e001 = {
  id: "e001",
  number: "001",
  routes: [{ path: "/findings", page: FindingsPage as ComponentType }],
};

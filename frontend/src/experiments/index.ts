import { e001 } from "./e001_obsession";

/** Registered experiments (ARCHITECTURE.md, "Experiments as plug-ins"). Adding one means
 * adding it here; shared modules need no other change. */
export const experiments = [e001];

export const experimentRoutes = experiments.flatMap((e) => e.routes);

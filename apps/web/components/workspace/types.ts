import type { ProjectDetail } from "@/lib/types";

export type TabId =
  | "source"
  | "analysis"
  | "questions"
  | "scope"
  | "dod"
  | "brief"
  | "changes";

/** Props every workspace tab receives from Workspace. */
export interface TabProps {
  projectId: number;
  detail: ProjectDetail;
  /** Re-fetch GET /projects/{id} and replace the shown data. */
  reload: () => Promise<void>;
  /** Use when an API call already returned a full ProjectDetail (analyse). */
  setDetail: (d: ProjectDetail) => void;
  /** Jump to another tab. */
  goTo: (tab: TabId) => void;
}

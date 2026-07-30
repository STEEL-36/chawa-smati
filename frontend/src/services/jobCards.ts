import { api } from "@/services/api";

export type JobCardStatus = "draft" | "scheduled" | "in_progress" | "completed" | "cancelled";
export type JobCardLineType = "part" | "labour";

export type JobCardLine = {
  id?: number;
  product_id?: number | null;
  product_name: string;
  quantity: number;
  unit_price: number;
  line_type: JobCardLineType | string;
};

export type JobCardWorkflow = {
  stage?: string | null;
  checklist?: Record<string, boolean>;
  checklist_template?: Array<{ id: string; label: string; required?: boolean }>;
  history?: Array<Record<string, unknown>>;
  automations?: Array<Record<string, unknown>>;
  invoice_id?: number | null;
  notifications?: Array<Record<string, unknown>>;
  allowed_next?: string[];
  process_key?: string | null;
  process_label?: string | null;
};

export type JobCard = {
  id: number;
  public_id?: string;
  title: string;
  status: JobCardStatus | string;
  customer_name?: string;
  customer_id?: number | null;
  scheduled_at?: string | null;
  assigned_user_id?: number | null;
  notes?: string;
  lines?: JobCardLine[];
  created_at?: string | null;
  workflow?: JobCardWorkflow;
};

export type WorkflowBoard = {
  enabled: boolean;
  process_key?: string;
  process_label?: string;
  stages?: Array<{ id: string; label: string; optional?: boolean }>;
  counts?: Record<string, number>;
  open_jobs?: number;
  terminal_stages?: string[];
};

export async function fetchJobCards(status?: string): Promise<JobCard[]> {
  const { data } = await api.get<JobCard[]>("/services/job-cards", {
    params: status ? { status } : undefined,
  });
  return data;
}

export async function fetchWorkflowBoard(): Promise<WorkflowBoard> {
  const { data } = await api.get<WorkflowBoard>("/services/workflow-board");
  return data;
}

export async function createJobCard(payload: {
  title: string;
  customer_name?: string;
  notes?: string;
  status?: string;
  scheduled_at?: string | null;
  workflow_stage?: string | null;
  lines?: JobCardLine[];
}): Promise<JobCard> {
  const { data } = await api.post<JobCard>("/services/job-cards", payload);
  return data;
}

export async function updateJobCard(
  id: number,
  payload: Partial<{
    title: string;
    customer_name: string;
    notes: string;
    status: string;
    scheduled_at: string | null;
    clear_scheduled_at: boolean;
    workflow_stage: string;
    checklist: Record<string, boolean>;
    lines: JobCardLine[];
  }>,
): Promise<JobCard> {
  const { data } = await api.put<JobCard>(`/services/job-cards/${id}`, payload);
  return data;
}

export async function deleteJobCard(id: number): Promise<void> {
  await api.delete(`/services/job-cards/${id}`);
}

/** TypeScript interfaces matching backend Pydantic schemas. */

export interface SessionCreate {
  name: string;
  pipeline_type: PipelineType;
  description?: string;
}

export interface SessionResponse {
  id: number;
  name: string;
  pipeline_type: string;
  description: string;
  status: SessionStatus;
  created_at: string;
  updated_at: string;
  artifact_count: number;
  finding_count: number;
}

export type PipelineType =
  | 'airflow'
  | 'dbt'
  | 'spark'
  | 'kafka'
  | 'flink'
  | 'dagster'
  | 'custom_etl';

export type SessionStatus =
  | 'idle'
  | 'investigating'
  | 'complete'
  | 'failed';

export type FileType = 'log' | 'schema' | 'trace' | 'dataset';

export interface ArtifactCreate {
  name: string;
  file_type: FileType;
  content: string;
}

export interface ArtifactResponse {
  id: number;
  session_id: number;
  name: string;
  file_type: string;
  content: string;
  created_at: string;
}

export interface InvestigationStepResponse {
  id: number;
  session_id: number;
  step_type: string;
  content: Record<string, unknown>;
  step_number: number;
  created_at: string;
}

export interface FindingResponse {
  id: number;
  session_id: number;
  finding_type: string;
  title: string;
  content: Record<string, unknown>;
  confidence_score: number;
  created_at: string;
}

export interface ReportResponse {
  session_id: number;
  session_name: string;
  pipeline_type: string;
  report_markdown: string;
}

/** SSE stream event */
export interface StreamEvent {
  event: string;
  step_type?: string;
  step_number?: number;
  content?: Record<string, unknown>;
  message?: string;
  status?: string;
  step_count?: number;
  finding_count?: number;
}
/** API response & model types matching backend schemas. */

// ── Enums ───────────────────────────────────────────────────────

export type JobStatus = "pending" | "in_progress" | "completed" | "failed" | "cancelled";
export type ContractStatus = "uploaded" | "extracting" | "segmenting" | "embedding" | "ready" | "failed";
export type RiskLevel = "critical" | "high" | "medium" | "low" | "info";
export type ExportFormat = "json" | "html" | "docx" | "pdf";

export type ClauseType =
  | "indemnification"
  | "limitation_of_liability"
  | "termination"
  | "confidentiality"
  | "intellectual_property"
  | "governing_law"
  | "dispute_resolution"
  | "force_majeure"
  | "payment_terms"
  | "representations_warranties"
  | "assignment"
  | "insurance"
  | "definitions"
  | "other";

// ── Auth ────────────────────────────────────────────────────────

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
}

// ── Contracts ───────────────────────────────────────────────────

export interface ContractSummary {
  id: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  status: ContractStatus;
  page_count: number | null;
  created_at: string;
  updated_at: string;
}

export interface ContractDetail extends ContractSummary {
  clauses: ClauseResponse[];
  metadata_json: Record<string, unknown> | null;
}

export interface ClauseResponse {
  id: string;
  clause_type: string;
  clause_label: string;
  text: string;
  page_number: number | null;
  heading_confidence: number | null;
  classification_confidence: number | null;
}

export interface ContractListResponse {
  items: ContractSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface ContractUploadResponse {
  id: string;
  filename: string;
  status: string;
  job_id: string;
}

// ── Search ──────────────────────────────────────────────────────

export interface SearchResult {
  clause_id: string;
  contract_id: string;
  contract_filename: string;
  clause_type: string;
  clause_label: string;
  text: string;
  score: number;
  page_number: number | null;
}

export interface SearchResponse {
  results: SearchResult[];
  query: string;
  total_results: number;
  retrieval_time_ms: number;
  reranked: boolean;
}

// ── Comparison ──────────────────────────────────────────────────

export interface ClauseMatch {
  clause_a_id: string;
  clause_b_id: string;
  clause_type: string;
  clause_a_label: string;
  clause_b_label: string;
  clause_a_text: string;
  clause_b_text: string;
  similarity_score: number;
  is_significant_change: boolean;
  diff_summary: string | null;
}

export interface MissingClause {
  clause_id: string;
  clause_type: string;
  clause_label: string;
  text: string;
  present_in: "a" | "b";
  risk_level: RiskLevel;
}

export interface RiskAssessment {
  clause_type: string;
  risk_level: RiskLevel;
  risk_score: number;
  risk_factors: string[];
  keywords_found: string[];
  recommendation: string;
}

export interface ComparisonResponse {
  comparison_id: string;
  contract_a_id: string;
  contract_b_id: string;
  contract_a_filename: string;
  contract_b_filename: string;
  matched_clauses: ClauseMatch[];
  missing_in_a: MissingClause[];
  missing_in_b: MissingClause[];
  risk_assessments: RiskAssessment[];
  overall_risk_level: RiskLevel;
  overall_risk_score: number;
  total_clauses_compared: number;
  significant_changes: number;
  processing_time_ms: number;
}

// ── Redline ─────────────────────────────────────────────────────

export interface RedlineChange {
  clause_type: string;
  clause_label: string;
  original_text: string;
  suggested_text: string;
  justification: string;
  change_type: string;
  confidence: number;
  risk_level: RiskLevel;
}

export interface RedlineResponse {
  redline_id: string;
  comparison_id: string;
  contract_a_filename: string;
  contract_b_filename: string;
  changes: RedlineChange[];
  total_changes: number;
  overall_assessment: string;
  processing_time_ms: number;
}

// ── Jobs ────────────────────────────────────────────────────────

export interface JobResponse {
  id: string;
  task_type: string;
  status: JobStatus;
  progress: number;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface JobListResponse {
  items: JobResponse[];
  total: number;
  page: number;
  page_size: number;
}

// ── Health ──────────────────────────────────────────────────────

export interface HealthResponse {
  status: "healthy" | "degraded" | "unhealthy";
  version: string;
  uptime_seconds: number;
  dependencies?: Record<string, {
    status: string;
    latency_ms: number;
  }>;
}

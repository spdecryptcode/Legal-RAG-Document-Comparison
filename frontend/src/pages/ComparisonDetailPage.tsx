import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { FileEdit } from "lucide-react";
import api from "../lib/api";
import { RiskBadge, Spinner, EmptyState, ProgressBar } from "../components/ui";
import { useJobPolling } from "../hooks/useJobPolling";
import toast from "react-hot-toast";
import type { ComparisonResponse } from "../types";
import { useState } from "react";

export default function ComparisonDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [jobId, _setJobId] = useState<string | null>(null);
  const [generatingRedline, setGeneratingRedline] = useState(false);
  const navigate = useNavigate();

  // Poll job if we have a job ID
  const { data: job } = useJobPolling(jobId);

  // Fetch comparison result when job completes
  const { data: comparison, isLoading } = useQuery<ComparisonResponse>({
    queryKey: ["comparison", id],
    queryFn: async () => (await api.get(`/analysis/compare/${id}`)).data,
    enabled: !!id && (!jobId || job?.status === "completed"),
  });

  if (isLoading && !jobId) {
    return (
      <div className="flex justify-center py-12">
        <Spinner />
      </div>
    );
  }

  // Show progress if job still running
  if (jobId && job && job.status !== "completed" && job.status !== "failed") {
    return (
      <div className="max-w-lg mx-auto mt-20 text-center">
        <Spinner size="lg" />
        <p className="text-lg font-medium mt-4">Comparing contracts...</p>
        <p className="text-sm text-gray-500 mt-1">
          Status: {job.status} ({Math.round(job.progress * 100)}%)
        </p>
        <div className="mt-4">
          <ProgressBar value={job.progress} />
        </div>
      </div>
    );
  }

  if (job?.status === "failed") {
    return (
      <EmptyState
        title="Comparison failed"
        description={job.error_message || "An error occurred during comparison."}
      />
    );
  }

  if (!comparison) {
    return <EmptyState title="Not found" description="Comparison not found." />;
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">
            Comparison Results
          </h2>
          <p className="text-sm text-gray-500 mt-1">
            {comparison.contract_a_filename} vs {comparison.contract_b_filename}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={async () => {
              setGeneratingRedline(true);
              try {
                const { data } = await api.post(
                  "/redline",
                  { comparison_id: id },
                  { timeout: 30_000 }
                );
                toast.success("Redline generation started");
                navigate(`/redline/${data.redline_id}`);
              } catch {
                // handled by interceptor
              } finally {
                setGeneratingRedline(false);
              }
            }}
            disabled={generatingRedline}
            className="btn-primary flex items-center gap-2"
          >
            <FileEdit className="w-4 h-4" />
            {generatingRedline ? "Starting..." : "Generate Redline"}
          </button>
          <RiskBadge level={comparison.overall_risk_level} />
        </div>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
        <div className="card text-center">
          <p className="text-2xl font-bold">{comparison.total_clauses_compared}</p>
          <p className="text-xs text-gray-500">Matched Clauses</p>
        </div>
        <div className="card text-center">
          <p className="text-2xl font-bold text-orange-600">
            {comparison.significant_changes}
          </p>
          <p className="text-xs text-gray-500">Significant Changes</p>
        </div>
        <div className="card text-center">
          <p className="text-2xl font-bold text-red-600">
            {comparison.missing_in_a.length + comparison.missing_in_b.length}
          </p>
          <p className="text-xs text-gray-500">Missing Clauses</p>
        </div>
        <div className="card text-center">
          <p className="text-2xl font-bold">
            {(comparison.overall_risk_score * 100).toFixed(0)}%
          </p>
          <p className="text-xs text-gray-500">Risk Score</p>
        </div>
      </div>

      {/* Matched clauses */}
      <h3 className="text-lg font-semibold mb-4">
        Matched Clauses ({comparison.matched_clauses.length})
      </h3>
      <div className="space-y-4 mb-8">
        {comparison.matched_clauses.map((m) => (
          <div
            key={`${m.clause_a_id}-${m.clause_b_id}`}
            className={`card border-l-4 ${
              m.is_significant_change ? "border-l-orange-500" : "border-l-green-500"
            }`}
          >
            <div className="flex items-center justify-between mb-3">
              <span className="badge-info">{m.clause_type}</span>
              <span className="text-sm text-gray-500">
                Similarity: {(m.similarity_score * 100).toFixed(1)}%
              </span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">
                  Contract A — {m.clause_a_label}
                </p>
                <p className="text-sm text-gray-700 whitespace-pre-wrap">
                  {m.clause_a_text.slice(0, 500)}
                  {m.clause_a_text.length > 500 ? "..." : ""}
                </p>
              </div>
              <div>
                <p className="text-xs font-medium text-gray-500 mb-1">
                  Contract B — {m.clause_b_label}
                </p>
                <p className="text-sm text-gray-700 whitespace-pre-wrap">
                  {m.clause_b_text.slice(0, 500)}
                  {m.clause_b_text.length > 500 ? "..." : ""}
                </p>
              </div>
            </div>
            {m.diff_summary && (
              <p className="text-xs text-gray-400 mt-2">{m.diff_summary}</p>
            )}
          </div>
        ))}
      </div>

      {/* Missing clauses */}
      {(comparison.missing_in_a.length > 0 ||
        comparison.missing_in_b.length > 0) && (
        <>
          <h3 className="text-lg font-semibold mb-4">Missing Clauses</h3>
          <div className="space-y-3 mb-8">
            {[...comparison.missing_in_a, ...comparison.missing_in_b].map(
              (m) => (
                <div key={m.clause_id} className="card border-l-4 border-l-red-400">
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-2">
                      <span className="badge-info">{m.clause_type}</span>
                      <span className="text-xs text-gray-500">
                        Present only in Contract {m.present_in.toUpperCase()}
                      </span>
                    </div>
                    <RiskBadge level={m.risk_level} />
                  </div>
                  <p className="text-sm text-gray-700 whitespace-pre-wrap">
                    {m.text.slice(0, 300)}
                    {m.text.length > 300 ? "..." : ""}
                  </p>
                </div>
              )
            )}
          </div>
        </>
      )}

      {/* Risk assessments */}
      <h3 className="text-lg font-semibold mb-4">Risk Assessments</h3>
      <div className="space-y-3">
        {comparison.risk_assessments
          .sort((a, b) => b.risk_score - a.risk_score)
          .map((r, i) => (
            <div key={i} className="card">
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">{r.clause_type}</span>
                <RiskBadge level={r.risk_level} />
              </div>
              <p className="text-sm text-gray-600">{r.recommendation}</p>
              {r.keywords_found.length > 0 && (
                <div className="flex flex-wrap gap-1 mt-2">
                  {r.keywords_found.map((kw) => (
                    <span
                      key={kw}
                      className="px-2 py-0.5 text-xs bg-gray-100 text-gray-600 rounded"
                    >
                      {kw}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
      </div>
    </div>
  );
}

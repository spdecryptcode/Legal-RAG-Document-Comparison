import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Download, Loader2 } from "lucide-react";
import api from "../lib/api";
import { RiskBadge, Spinner, EmptyState } from "../components/ui";
import toast from "react-hot-toast";
import type { RedlineResponse, ExportFormat } from "../types";
import { useState } from "react";

export default function RedlinePage() {
  const { id } = useParams<{ id: string }>();
  const [exporting, setExporting] = useState(false);

  const { data, isLoading } = useQuery<
    RedlineResponse & { status?: string; error_message?: string }
  >({
    queryKey: ["redline", id],
    queryFn: async () => (await api.get(`/redline/${id}`)).data,
    enabled: !!id,
    refetchInterval: (query) => {
      const d = query.state.data;
      if (d && (d as any).status === "processing") return 3000;
      return false;
    },
  });

  const handleExport = async (format: ExportFormat) => {
    if (!id) return;
    setExporting(true);
    try {
      const { data } = await api.post("/export", {
        redline_id: id,
        format,
      });
      // Download via API (works with Vite proxy or direct)
      const link = document.createElement("a");
      link.href = data.download_url;
      link.download = data.filename || `redline.${format}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      toast.success(`Export ready (${format.toUpperCase()})`);
    } catch {
      // handled by interceptor
    } finally {
      setExporting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex justify-center py-12">
        <Spinner />
      </div>
    );
  }

  if (!data) {
    return <EmptyState title="Not found" description="Redline not found." />;
  }

  // Still processing
  if ((data as any).status === "processing") {
    return (
      <div className="flex flex-col items-center justify-center py-20 gap-4">
        <Loader2 className="w-10 h-10 text-indigo-600 animate-spin" />
        <h3 className="text-lg font-semibold text-gray-700">
          Generating Redline Suggestions...
        </h3>
        <p className="text-sm text-gray-500 max-w-md text-center">
          The AI is analyzing clause pairs and generating legal redline
          suggestions. This typically takes 1-3 minutes.
        </p>
      </div>
    );
  }

  // Failed
  if ((data as any).status === "failed") {
    return (
      <EmptyState
        title="Redline Failed"
        description={(data as any).error_message || "An error occurred during redline generation."}
      />
    );
  }

  const redline = data as RedlineResponse;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">Redline Results</h2>
          <p className="text-sm text-gray-500 mt-1">
            {redline.contract_a_filename} vs {redline.contract_b_filename} &middot;{" "}
            {redline.total_changes} changes
          </p>
        </div>
        <div className="flex gap-2">
          {(["html", "docx", "json"] as ExportFormat[]).map((fmt) => (
            <button
              key={fmt}
              onClick={() => handleExport(fmt)}
              disabled={exporting}
              className="btn-secondary text-xs flex items-center gap-1"
            >
              <Download className="w-3 h-3" />
              {fmt.toUpperCase()}
            </button>
          ))}
        </div>
      </div>

      {/* Overall assessment */}
      {redline.overall_assessment && (
        <div className="card mb-6 bg-blue-50 border-blue-200">
          <h3 className="text-sm font-semibold text-blue-800 mb-1">
            Overall Assessment
          </h3>
          <p className="text-sm text-blue-700">{redline.overall_assessment}</p>
        </div>
      )}

      {/* Changes */}
      <div className="space-y-4">
        {redline.changes.map((change, i) => (
          <div key={i} className="card">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold text-gray-400">#{i + 1}</span>
                <span className="badge-info">{change.clause_type}</span>
                <span className="text-xs text-gray-500">
                  {change.clause_label}
                </span>
              </div>
              <div className="flex items-center gap-2">
                <span className="text-xs text-gray-400">
                  {(change.confidence * 100).toFixed(0)}% confidence
                </span>
                <RiskBadge level={change.risk_level} />
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-3">
              <div className="p-3 bg-red-50 rounded-lg border border-red-100">
                <p className="text-xs font-medium text-red-600 mb-1">
                  Original
                </p>
                <p className="text-sm text-red-800 line-through">
                  {change.original_text}
                </p>
              </div>
              <div className="p-3 bg-green-50 rounded-lg border border-green-100">
                <p className="text-xs font-medium text-green-600 mb-1">
                  Suggested
                </p>
                <p className="text-sm text-green-800 font-medium">
                  {change.suggested_text}
                </p>
              </div>
            </div>

            <p className="text-sm text-gray-600">{change.justification}</p>

            <div className="flex items-center gap-3 mt-2 text-xs text-gray-400">
              <span>Type: {change.change_type}</span>
            </div>
          </div>
        ))}
      </div>

      {redline.processing_time_ms > 0 && (
        <p className="text-xs text-gray-400 mt-6 text-right">
          Processed in {(redline.processing_time_ms / 1000).toFixed(1)}s
        </p>
      )}
    </div>
  );
}

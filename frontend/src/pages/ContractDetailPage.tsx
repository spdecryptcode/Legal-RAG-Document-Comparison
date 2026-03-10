import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import api from "../lib/api";
import { StatusBadge, Spinner, EmptyState } from "../components/ui";
import type { ContractDetail } from "../types";

export default function ContractDetailPage() {
  const { id } = useParams<{ id: string }>();

  const { data: contract, isLoading } = useQuery<ContractDetail>({
    queryKey: ["contract", id],
    queryFn: async () => (await api.get(`/contracts/${id}`)).data,
    enabled: !!id,
  });

  if (isLoading) {
    return (
      <div className="flex justify-center py-12">
        <Spinner />
      </div>
    );
  }

  if (!contract) {
    return <EmptyState title="Not found" description="Contract not found." />;
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-gray-900">
            {contract.filename}
          </h2>
          <p className="text-sm text-gray-500 mt-1">
            {contract.file_type.toUpperCase()} &middot;{" "}
            {(contract.file_size_bytes / 1024 / 1024).toFixed(2)} MB
            {contract.page_count ? ` · ${contract.page_count} pages` : ""}
          </p>
        </div>
        <StatusBadge status={contract.status} />
      </div>

      {/* Clauses */}
      <div className="space-y-4">
        <h3 className="text-lg font-semibold">
          Clauses ({contract.clauses?.length ?? 0})
        </h3>

        {contract.clauses?.length ? (
          contract.clauses.map((clause) => (
            <div key={clause.id} className="card">
              <div className="flex items-center justify-between mb-2">
                <h4 className="text-sm font-semibold text-gray-800">
                  {clause.clause_label}
                </h4>
                <span className="badge-info">{clause.clause_type}</span>
              </div>
              <p className="text-sm text-gray-600 whitespace-pre-wrap leading-relaxed">
                {clause.text}
              </p>
              <div className="flex gap-4 mt-3 text-xs text-gray-400">
                {clause.page_number && <span>Page {clause.page_number}</span>}
                {clause.classification_confidence != null && (
                  <span>
                    Confidence: {(clause.classification_confidence * 100).toFixed(0)}%
                  </span>
                )}
              </div>
            </div>
          ))
        ) : (
          <EmptyState
            title="No clauses"
            description={
              contract.status === "ready"
                ? "No clauses were extracted from this contract."
                : "Clauses will appear once processing completes."
            }
          />
        )}
      </div>
    </div>
  );
}

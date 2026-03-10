import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import api from "../lib/api";
import { Spinner } from "../components/ui";
import toast from "react-hot-toast";
import type { ContractListResponse } from "../types";

export default function ComparePage() {
  const [contractA, setContractA] = useState("");
  const [contractB, setContractB] = useState("");
  const [isComparing, setIsComparing] = useState(false);
  const navigate = useNavigate();

  const { data: contracts, isLoading } = useQuery<ContractListResponse>({
    queryKey: ["contracts", { page: 1, page_size: 100 }],
    queryFn: async () =>
      (await api.get("/contracts", { params: { page: 1, page_size: 100, status: "ready" } }))
        .data,
  });

  const handleCompare = async () => {
    if (!contractA || !contractB) {
      toast.error("Select two contracts to compare");
      return;
    }
    if (contractA === contractB) {
      toast.error("Select two different contracts");
      return;
    }

    setIsComparing(true);
    try {
      const { data } = await api.post("/analysis/compare", {
        contract_id_a: contractA,
        contract_id_b: contractB,
      }, { timeout: 120_000 });
      toast.success("Comparison completed");
      navigate(`/compare/${data.comparison_id}`);
    } catch {
      // handled by interceptor
    } finally {
      setIsComparing(false);
    }
  };

  const readyContracts = contracts?.items?.filter((c) => c.status === "ready") ?? [];

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-900 mb-6">
        Compare Contracts
      </h2>

      <div className="card max-w-2xl">
        <p className="text-sm text-gray-600 mb-6">
          Select two contracts to compare clause-by-clause with risk assessment.
        </p>

        {isLoading ? (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        ) : readyContracts.length < 2 ? (
          <p className="text-sm text-gray-500">
            You need at least 2 processed contracts to compare. Upload and
            process contracts first.
          </p>
        ) : (
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Contract A
              </label>
              <select
                value={contractA}
                onChange={(e) => setContractA(e.target.value)}
                className="input"
              >
                <option value="">Select contract...</option>
                {readyContracts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.filename}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Contract B
              </label>
              <select
                value={contractB}
                onChange={(e) => setContractB(e.target.value)}
                className="input"
              >
                <option value="">Select contract...</option>
                {readyContracts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.filename}
                  </option>
                ))}
              </select>
            </div>

            <button
              onClick={handleCompare}
              disabled={isComparing || !contractA || !contractB}
              className="btn-primary w-full mt-4"
            >
              {isComparing ? "Starting comparison..." : "Compare Contracts"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

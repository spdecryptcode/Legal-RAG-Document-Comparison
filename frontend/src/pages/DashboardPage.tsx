import { useQuery } from "@tanstack/react-query";
import { FileText, GitCompareArrows, AlertTriangle, CheckCircle } from "lucide-react";
import api from "../lib/api";
import type { HealthResponse, ContractListResponse, JobListResponse } from "../types";

export default function DashboardPage() {
  const { data: health } = useQuery<HealthResponse>({
    queryKey: ["health"],
    queryFn: async () => (await api.get("/health")).data,
    refetchInterval: 30_000,
  });

  const { data: contracts } = useQuery<ContractListResponse>({
    queryKey: ["contracts", { page: 1, page_size: 5 }],
    queryFn: async () =>
      (await api.get("/contracts", { params: { page: 1, page_size: 5 } })).data,
  });

  const { data: jobs } = useQuery<JobListResponse>({
    queryKey: ["jobs", { page: 1, page_size: 5 }],
    queryFn: async () =>
      (await api.get("/jobs", { params: { page: 1, page_size: 5 } })).data,
  });

  const ready = contracts?.items?.filter((c) => c.status === "ready").length ?? 0;
  const processing = contracts?.items?.filter((c) =>
    ["uploaded", "extracting", "segmenting", "embedding"].includes(c.status)
  ).length ?? 0;

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Dashboard</h2>

      {/* Stats */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
        <StatCard
          label="System Status"
          value={health?.status ?? "—"}
          icon={health?.status === "healthy" ? CheckCircle : AlertTriangle}
          color={health?.status === "healthy" ? "text-green-600" : "text-yellow-600"}
        />
        <StatCard
          label="Total Contracts"
          value={String(contracts?.total ?? 0)}
          icon={FileText}
          color="text-primary-600"
        />
        <StatCard
          label="Ready"
          value={String(ready)}
          icon={CheckCircle}
          color="text-green-600"
        />
        <StatCard
          label="Processing"
          value={String(processing)}
          icon={GitCompareArrows}
          color="text-yellow-600"
        />
      </div>

      {/* Recent activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h3 className="text-lg font-semibold mb-4">Recent Contracts</h3>
          {contracts?.items?.length ? (
            <ul className="space-y-3">
              {contracts.items.map((c) => (
                <li key={c.id} className="flex items-center justify-between text-sm">
                  <span className="truncate font-medium">{c.filename}</span>
                  <span className={`badge ${c.status === "ready" ? "badge-success" : "badge-warning"}`}>
                    {c.status}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-gray-500">No contracts yet.</p>
          )}
        </div>

        <div className="card">
          <h3 className="text-lg font-semibold mb-4">Recent Jobs</h3>
          {jobs?.items?.length ? (
            <ul className="space-y-3">
              {jobs.items.map((j) => (
                <li key={j.id} className="flex items-center justify-between text-sm">
                  <span className="truncate font-medium">{j.task_type}</span>
                  <span className={`badge ${
                    j.status === "completed"
                      ? "badge-success"
                      : j.status === "failed"
                        ? "badge-danger"
                        : "badge-warning"
                  }`}>
                    {j.status} {j.progress < 1 ? `(${Math.round(j.progress * 100)}%)` : ""}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-gray-500">No jobs yet.</p>
          )}
        </div>
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  icon: Icon,
  color,
}: {
  label: string;
  value: string;
  icon: React.ComponentType<{ className?: string }>;
  color: string;
}) {
  return (
    <div className="card flex items-center gap-4">
      <div className={`p-3 rounded-lg bg-gray-50 ${color}`}>
        <Icon className="w-6 h-6" />
      </div>
      <div>
        <p className="text-sm text-gray-500">{label}</p>
        <p className="text-xl font-bold">{value}</p>
      </div>
    </div>
  );
}

import type { RiskLevel } from "../types";

const riskColors: Record<RiskLevel, string> = {
  critical: "bg-red-100 text-red-800 border-red-200",
  high: "bg-orange-100 text-orange-800 border-orange-200",
  medium: "bg-yellow-100 text-yellow-800 border-yellow-200",
  low: "bg-green-100 text-green-800 border-green-200",
  info: "bg-blue-100 text-blue-800 border-blue-200",
};

export function RiskBadge({ level }: { level: RiskLevel }) {
  return (
    <span
      className={`badge border ${riskColors[level] || riskColors.info}`}
    >
      {level.toUpperCase()}
    </span>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    ready: "badge-success",
    completed: "badge-success",
    pending: "badge-info",
    in_progress: "badge-warning",
    extracting: "badge-warning",
    segmenting: "badge-warning",
    embedding: "badge-warning",
    failed: "badge-danger",
    uploaded: "badge-info",
  };

  return (
    <span className={colors[status] || "badge-info"}>
      {status.replace(/_/g, " ").toUpperCase()}
    </span>
  );
}

export function ProgressBar({ value }: { value: number }) {
  const pct = Math.round(value * 100);
  return (
    <div className="w-full bg-gray-200 rounded-full h-2">
      <div
        className="bg-primary-600 h-2 rounded-full transition-all duration-300"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="text-center py-12">
      <h3 className="text-lg font-medium text-gray-900">{title}</h3>
      <p className="mt-2 text-sm text-gray-500">{description}</p>
      {action && <div className="mt-6">{action}</div>}
    </div>
  );
}

export function Spinner({ size = "md" }: { size?: "sm" | "md" | "lg" }) {
  const sizes = { sm: "h-4 w-4", md: "h-8 w-8", lg: "h-12 w-12" };
  return (
    <div
      className={`animate-spin rounded-full border-b-2 border-primary-600 ${sizes[size]}`}
    />
  );
}

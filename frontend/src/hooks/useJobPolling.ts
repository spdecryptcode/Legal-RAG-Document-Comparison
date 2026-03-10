import { useQuery } from "@tanstack/react-query";
import api from "../lib/api";
import type { JobResponse } from "../types";

/**
 * Poll a job until it completes.
 * Polls every 2 seconds while pending/in_progress.
 */
export function useJobPolling(jobId: string | null) {
  return useQuery<JobResponse>({
    queryKey: ["job", jobId],
    queryFn: async () => {
      const { data } = await api.get<JobResponse>(`/jobs/${jobId}`);
      return data;
    },
    enabled: !!jobId,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      if (status === "completed" || status === "failed" || status === "cancelled") {
        return false; // Stop polling
      }
      return 2000; // Poll every 2s
    },
  });
}

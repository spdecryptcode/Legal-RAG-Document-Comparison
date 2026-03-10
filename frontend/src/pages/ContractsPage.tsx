import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { FileText, Trash2 } from "lucide-react";
import api from "../lib/api";
import FileUpload from "../components/FileUpload";
import { StatusBadge, EmptyState, Spinner } from "../components/ui";
import toast from "react-hot-toast";
import type { ContractListResponse } from "../types";
import { useState } from "react";

export default function ContractsPage() {
  const [page, setPage] = useState(1);
  const queryClient = useQueryClient();

  const { data, isLoading } = useQuery<ContractListResponse>({
    queryKey: ["contracts", { page }],
    queryFn: async () =>
      (await api.get("/contracts", { params: { page, page_size: 20 } })).data,
  });

  const handleDelete = async (id: string, filename: string) => {
    if (!confirm(`Delete "${filename}"? This cannot be undone.`)) return;
    try {
      await api.delete(`/contracts/${id}`);
      toast.success(`Deleted "${filename}"`);
      queryClient.invalidateQueries({ queryKey: ["contracts"] });
    } catch {
      // handled by interceptor
    }
  };

  const totalPages = data ? Math.ceil(data.total / 20) : 1;

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-900 mb-6">Contracts</h2>

      <FileUpload
        onUploadComplete={() =>
          queryClient.invalidateQueries({ queryKey: ["contracts"] })
        }
      />

      <div className="mt-8">
        {isLoading ? (
          <div className="flex justify-center py-12">
            <Spinner />
          </div>
        ) : !data?.items?.length ? (
          <EmptyState
            title="No contracts"
            description="Upload a PDF or DOCX contract to get started."
          />
        ) : (
          <>
            <div className="card overflow-hidden p-0">
              <table className="w-full">
                <thead>
                  <tr className="bg-gray-50 border-b">
                    <th className="text-left text-xs font-medium text-gray-500 uppercase px-6 py-3">
                      File
                    </th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase px-6 py-3">
                      Type
                    </th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase px-6 py-3">
                      Pages
                    </th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase px-6 py-3">
                      Status
                    </th>
                    <th className="text-left text-xs font-medium text-gray-500 uppercase px-6 py-3">
                      Uploaded
                    </th>
                    <th className="px-6 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-200">
                  {data.items.map((c) => (
                    <tr key={c.id} className="hover:bg-gray-50 transition-colors">
                      <td className="px-6 py-4">
                        <Link
                          to={`/contracts/${c.id}`}
                          className="flex items-center gap-2 text-sm font-medium text-primary-600 hover:underline"
                        >
                          <FileText className="w-4 h-4" />
                          {c.filename}
                        </Link>
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500 uppercase">
                        {c.file_type}
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">
                        {c.page_count ?? "—"}
                      </td>
                      <td className="px-6 py-4">
                        <StatusBadge status={c.status} />
                      </td>
                      <td className="px-6 py-4 text-sm text-gray-500">
                        {new Date(c.created_at).toLocaleDateString()}
                      </td>
                      <td className="px-6 py-4 text-right">
                        <button
                          onClick={() => handleDelete(c.id, c.filename)}
                          className="p-1 text-gray-400 hover:text-red-600 transition-colors"
                          title="Delete"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {/* Pagination */}
            {totalPages > 1 && (
              <div className="flex items-center justify-between mt-4">
                <p className="text-sm text-gray-500">
                  {data.total} contracts total
                </p>
                <div className="flex gap-2">
                  <button
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                    disabled={page <= 1}
                    className="btn-secondary text-xs"
                  >
                    Previous
                  </button>
                  <span className="px-3 py-2 text-sm">
                    {page} / {totalPages}
                  </span>
                  <button
                    onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                    disabled={page >= totalPages}
                    className="btn-secondary text-xs"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}

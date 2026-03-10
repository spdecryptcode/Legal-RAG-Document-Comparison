import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Search as SearchIcon } from "lucide-react";
import api from "../lib/api";
import { Spinner, EmptyState } from "../components/ui";
import type { SearchResponse } from "../types";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [submitted, setSubmitted] = useState("");

  const { data, isLoading, isFetching } = useQuery<SearchResponse>({
    queryKey: ["search", submitted],
    queryFn: async () =>
      (await api.post("/search", { query: submitted, top_k: 10 })).data,
    enabled: !!submitted,
  });

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (query.trim()) setSubmitted(query.trim());
  };

  return (
    <div>
      <h2 className="text-2xl font-bold text-gray-900 mb-6">
        Semantic Search
      </h2>

      <form onSubmit={handleSearch} className="flex gap-3 mb-8">
        <div className="relative flex-1">
          <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-gray-400" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search across all contract clauses..."
            className="input pl-10"
          />
        </div>
        <button type="submit" disabled={!query.trim()} className="btn-primary">
          Search
        </button>
      </form>

      {isLoading || isFetching ? (
        <div className="flex justify-center py-12">
          <Spinner />
        </div>
      ) : data ? (
        <div>
          <p className="text-sm text-gray-500 mb-4">
            {data.total_results} results in {data.retrieval_time_ms.toFixed(0)} ms
          </p>

          {data.results.length ? (
            <div className="space-y-4">
              {data.results.map((r, i) => (
                <div key={r.clause_id} className="card">
                  <div className="flex items-center justify-between mb-2">
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-bold text-gray-400 w-6">
                        {i + 1}
                      </span>
                      <h4 className="text-sm font-semibold">{r.clause_label}</h4>
                      <span className="badge-info">{r.clause_type}</span>
                    </div>
                    <span className="text-xs text-gray-400">
                      Score: {(r.score * 100).toFixed(1)}%
                    </span>
                  </div>
                  <p className="text-sm text-gray-600 whitespace-pre-wrap leading-relaxed ml-9">
                    {r.text}
                  </p>
                  <p className="text-xs text-gray-400 mt-2 ml-9">
                    From: {r.contract_filename}
                    {r.page_number ? ` · Page ${r.page_number}` : ""}
                  </p>
                </div>
              ))}
            </div>
          ) : (
            <EmptyState
              title="No results"
              description="Try a different search query."
            />
          )}
        </div>
      ) : submitted ? (
        <EmptyState
          title="No results"
          description="No matching clauses found."
        />
      ) : null}
    </div>
  );
}

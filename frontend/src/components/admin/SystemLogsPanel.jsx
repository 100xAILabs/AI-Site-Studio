import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Copy,
  Check,
  Download,
  ExternalLink,
  Pause,
  Play,
  RefreshCw,
  Search,
  Terminal,
  Loader2,
} from "lucide-react";
import { api } from "@/lib/api";
import { API_BASE } from "@/lib/apiBase";
import { cn } from "@/lib/utils";
import "./SystemLogsPanel.css";

const LEVELS = ["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"];

export default function SystemLogsPanel({ authToken, standalone = false }) {
  const [source, setSource] = useState("all");
  const [level, setLevel] = useState("ALL");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [limit, setLimit] = useState(250);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [expandedRow, setExpandedRow] = useState(null);
  const [copied, setCopied] = useState(false);

  const queryParams = useMemo(() => {
    const params = new URLSearchParams();
    params.set("source", source);
    params.set("level", level);
    params.set("limit", String(limit));
    if (search.trim()) params.set("search", search.trim());
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    return params.toString();
  }, [source, level, limit, search, dateFrom, dateTo]);

  const { data, isLoading, isFetching, error, refetch, dataUpdatedAt } = useQuery({
    queryKey: ["admin-system-logs", queryParams],
    queryFn: () => api.get(`/admin/logs?${queryParams}`, authToken ?? undefined),
    enabled: !!authToken,
    refetchInterval: autoRefresh ? 3000 : false,
  });

  const entries = data?.entries || [];
  const files = data?.files || [];
  const counts = data?.counts_by_level || {};
  const totalMatched = data?.total_matched ?? entries.length;

  const lastUpdatedText = dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleString()
    : "—";

  const handleCopyAll = async () => {
    const text = entries
      .map((e) => `${e.timestamp} | ${e.level.padEnd(7)} | ${e.logger} | ${e.message}`)
      .join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  const handleDownload = async () => {
    try {
      const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {};
      const res = await fetch(`${API_BASE}/admin/logs/download?${queryParams}`, {
        headers,
        credentials: "include",
      });
      if (!res.ok) return;
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "ai-site-studio-logs.log";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch {
      // Ignore silent download failure
    }
  };

  return (
    <div className="logs-panel">
      <div className="logs-toolbar">
        <div className="logs-toolbar-top">
          <div className="logs-heading-group">
            <h2 className="logs-title">
              <Terminal className="w-4.5 h-4.5 text-primary" />
              All System Logs (Date &amp; Time)
            </h2>
            <p className="logs-subtitle">
              Unified API, Celery, Uvicorn &amp; terminal logs. Terminal output continues live as before.
              Last refreshed: {lastUpdatedText}
            </p>
          </div>
          <div className="logs-actions">
            <button
              type="button"
              className={cn("logs-btn", autoRefresh && "logs-btn-live")}
              onClick={() => setAutoRefresh((v) => !v)}
              title="Toggle 3s auto-refresh"
            >
              {autoRefresh ? (
                <>
                  <span className="logs-live-dot" aria-hidden="true" />
                  <Pause className="w-3.5 h-3.5" /> Live
                </>
              ) : (
                <>
                  <Play className="w-3.5 h-3.5" /> Paused
                </>
              )}
            </button>
            <button
              type="button"
              className="logs-btn"
              onClick={() => refetch()}
              disabled={isFetching}
            >
              <RefreshCw className={cn("w-3.5 h-3.5", isFetching && "animate-spin")} />
              Refresh
            </button>
            <button
              type="button"
              className="logs-btn"
              onClick={handleCopyAll}
              disabled={!entries.length}
            >
              {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
            <button
              type="button"
              className="logs-btn logs-btn-primary"
              onClick={handleDownload}
              disabled={!entries.length}
            >
              <Download className="w-3.5 h-3.5" />
              Download .log
            </button>
            {!standalone && (
              <Link to="/admin/logs" className="logs-btn">
                <ExternalLink className="w-3.5 h-3.5" />
                Full Page
              </Link>
            )}
          </div>
        </div>

        <div className="logs-filters">
          <div className="logs-input-wrap">
            <Search className="w-4 h-4 logs-input-icon" />
            <input
              type="text"
              className="logs-input logs-input--icon"
              placeholder="Search message, logger, task ID, or error..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <select
            className="logs-select"
            value={source}
            onChange={(e) => setSource(e.target.value)}
            aria-label="Log source filter"
          >
            <option value="all">All Log Sources</option>
            <option value="studio">studio.log (Unified)</option>
            <option value="api">API (api-*.log)</option>
            <option value="celery">Celery (celery-*.log)</option>
            <option value="server">Server / Terminal (server-*.log)</option>
            {files.length > 0 && (
              <optgroup label="Specific Log Files">
                {files.slice(0, 25).map((f) => (
                  <option key={f.name} value={f.name}>
                    {f.name}
                  </option>
                ))}
              </optgroup>
            )}
          </select>
          <input
            type="date"
            className="logs-input"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="From date"
            title="From date"
          />
          <input
            type="date"
            className="logs-input"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="To date"
            title="To date"
          />
          <select
            className="logs-select"
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
            aria-label="Max log lines"
          >
            <option value={100}>Latest 100</option>
            <option value={250}>Latest 250</option>
            <option value={500}>Latest 500</option>
            <option value={1000}>Latest 1000</option>
          </select>
        </div>

        <div className="logs-level-strip">
          <div className="logs-level-pills">
            {LEVELS.map((lvl) => {
              const count = lvl === "ALL"
                ? Object.values(counts).reduce((sum, n) => sum + (n || 0), 0)
                : counts[lvl] || 0;
              return (
                <button
                  key={lvl}
                  type="button"
                  className={cn("logs-pill", level === lvl && "is-active")}
                  onClick={() => setLevel(lvl)}
                >
                  {lvl} ({count})
                </button>
              );
            })}
          </div>
          <span className="logs-meta-note">
            Showing {entries.length} of {totalMatched} matched • {files.length} log file(s)
          </span>
        </div>
      </div>

      {error && (
        <div className="logs-error-banner">
          Failed to load logs: {error.message || "Admin access required or backend unreachable."}
        </div>
      )}

      <div className="logs-table-card">
        {isLoading ? (
          <div className="logs-empty">
            <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-primary" />
            Loading system logs...
          </div>
        ) : entries.length === 0 ? (
          <div className="logs-empty">
            No log entries match your current filters.
          </div>
        ) : (
          <div className="logs-table-scroll">
            <table className="logs-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Time</th>
                  <th>Level</th>
                  <th>Source / Logger</th>
                  <th>Message</th>
                </tr>
              </thead>
              <tbody>
                {entries.map((entry, idx) => {
                  const rowKey = `${entry.file}-${entry.timestamp}-${idx}`;
                  const isExpanded = expandedRow === rowKey;
                  return (
                    <tr
                      key={rowKey}
                      className="logs-row"
                      onClick={() => setExpandedRow(isExpanded ? null : rowKey)}
                      title="Click to expand or collapse full message"
                    >
                      <td className="logs-cell-date">{entry.date}</td>
                      <td className="logs-cell-time">
                        {entry.time}
                        {entry.timestamp_source === "file_mtime" && (
                          <span className="logs-ts-approx" title="Legacy line without embedded timestamp; using file modified time">~</span>
                        )}
                      </td>
                      <td>
                        <span className={cn("logs-level-badge", `logs-level-${entry.level}`)}>
                          {entry.level}
                        </span>
                      </td>
                      <td className="logs-cell-source">
                        {entry.logger}
                        <span className="logs-source-file">{entry.file}</span>
                      </td>
                      <td>
                        <div className={cn("logs-cell-msg", !isExpanded && "is-collapsed")}>
                          {entry.message}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

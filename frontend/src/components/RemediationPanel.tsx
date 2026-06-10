import React, { useEffect, useState } from 'react';
import { getReport } from '../api/client';

interface Props {
  sessionId: number;
  refreshTrigger: number;
}

export default function RemediationPanel({ sessionId, refreshTrigger }: Props) {
  const [report, setReport] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;
    let cancelled = false;
    setLoading(true);
    setError(null);

    getReport(sessionId)
      .then((r) => { if (!cancelled) setReport(r.report_markdown); })
      .catch((err) => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });

    return () => { cancelled = true; };
  }, [sessionId, refreshTrigger]);

  const handleExport = () => {
    if (!report) return;
    const blob = new Blob([report], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `debug-report-session-${sessionId}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (!sessionId) {
    return (
      <div className="text-gray-400 text-center py-12 text-sm">
        Select a session to view the report.
      </div>
    );
  }

  if (loading) {
    return <div className="text-gray-500 text-sm text-center py-8">Loading report...</div>;
  }

  if (error) {
    return (
      <div className="text-center py-8">
        <div className="text-yellow-600 text-sm mb-2">Report not available yet.</div>
        <div className="text-gray-400 text-xs">Run an investigation to generate a report.</div>
      </div>
    );
  }

  if (!report) return null;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-gray-800">Full Investigation Report</h3>
        <button
          onClick={handleExport}
          className="bg-blue-600 text-white px-3 py-1.5 rounded-md hover:bg-blue-700 text-xs font-medium transition-colors"
        >
          Export Markdown
        </button>
      </div>

      <div className="bg-white border border-gray-200 rounded-lg p-4 max-h-[600px] overflow-y-auto">
        <pre className="text-xs text-gray-700 whitespace-pre-wrap font-mono leading-relaxed">
          {report}
        </pre>
      </div>
    </div>
  );
}
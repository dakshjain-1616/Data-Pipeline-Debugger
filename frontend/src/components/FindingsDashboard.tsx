import React, { useEffect, useState } from 'react';
import type { FindingResponse } from '../types';
import { getFindings } from '../api/client';

interface Props {
  sessionId: number;
  refreshTrigger: number;
}

export default function FindingsDashboard({ sessionId, refreshTrigger }: Props) {
  const [findings, setFindings] = useState<FindingResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sessionId) return;

    let ignored = false;
    setLoading(true);
    setError(null);

    getFindings(sessionId)
      .then((data) => { if (!ignored) setFindings(data); })
      .catch((err) => { if (!ignored) setError(err.message); })
      .finally(() => { if (!ignored) setLoading(false); });

    return () => { ignored = true; };
  }, [sessionId, refreshTrigger]);

  const rootCauses = findings.filter((f) => f.finding_type === 'root_cause');
  const dismisseds = findings.filter((f) => f.finding_type === 'dismissed_hypothesis');
  const remediations = findings.filter((f) => f.finding_type === 'remediation');

  if (!sessionId) {
    return (
      <div className="text-gray-400 text-center py-12 text-sm">
        Select a session to see findings.
      </div>
    );
  }

  if (loading) {
    return <div className="text-gray-500 text-sm text-center py-8">Loading findings...</div>;
  }

  if (error) {
    return <div className="text-red-500 text-sm text-center py-8">Error: {error}</div>;
  }

  if (findings.length === 0) {
    return (
      <div className="text-gray-400 text-center py-12 text-sm">
        No findings yet. Run an investigation first.
      </div>
    );
  }

  const renderContent = (content: Record<string, unknown>) => {
    const text = (content?.text as string) || JSON.stringify(content, null, 2);
    const lines = text.split('\n').filter(Boolean);
    return lines.map((line, i) => (
      <div key={i} className="text-xs text-gray-700">
        {line.startsWith('**') ? (
          <strong className="text-gray-900">{line.replace(/\*\*/g, '').trim()}</strong>
        ) : line.startsWith('*') ? (
          <span className="italic text-gray-600">{line.replace(/^\*/, '').trim()}</span>
        ) : (
          <span>{line}</span>
        )}
      </div>
    ));
  };

  const confidenceColor = (score: number) => {
    if (score >= 80) return 'text-green-600';
    if (score >= 50) return 'text-yellow-600';
    return 'text-red-600';
  };

  return (
    <div className="space-y-6">
      {/* Root Cause */}
      {rootCauses.length > 0 && (
        <section>
          <h3 className="text-sm font-semibold text-gray-800 mb-2 flex items-center gap-2">
            <span className="w-2 h-2 bg-red-500 rounded-full" />
            Root Cause
          </h3>
          <div className="bg-red-50 border border-red-200 rounded-lg p-4">
            {rootCauses.map((rc) => (
              <div key={rc.id}>
                <div className="flex items-center justify-between mb-2">
                  <h4 className="text-sm font-medium text-red-900">{rc.title}</h4>
                  <span className={`text-xs font-bold ${confidenceColor(rc.confidence_score)}`}>
                    {rc.confidence_score != null ? `${rc.confidence_score.toFixed(0)}% confidence` : 'N/A confidence'}
                  </span>
                </div>
                <div className="space-y-0.5">{renderContent(rc.content)}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Dismissed Hypotheses */}
      {dismisseds.length > 0 && (
        <section>
          <h3 className="text-sm font-semibold text-gray-800 mb-2 flex items-center gap-2">
            <span className="w-2 h-2 bg-gray-400 rounded-full" />
            Dismissed Hypotheses
          </h3>
          <div className="space-y-2">
            {dismisseds.map((d) => (
              <div key={d.id} className="bg-gray-50 border border-gray-200 rounded-lg p-3">
                <h4 className="text-xs font-medium text-gray-700 mb-1">{d.title}</h4>
                <div className="space-y-0.5">{renderContent(d.content)}</div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Remediation */}
      {remediations.length > 0 && (
        <section>
          <h3 className="text-sm font-semibold text-gray-800 mb-2 flex items-center gap-2">
            <span className="w-2 h-2 bg-green-500 rounded-full" />
            Remediation
          </h3>
          <div className="bg-green-50 border border-green-200 rounded-lg p-4">
            {remediations.map((r) => (
              <div key={r.id}>
                <div className="space-y-0.5">{renderContent(r.content)}</div>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
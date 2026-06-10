import React, { useEffect, useState, useCallback } from 'react';
import type { SessionResponse } from './types';
import { listSessions, startInvestigation } from './api/client';
import SessionCreator from './components/SessionCreator';
import ArtifactUploader from './components/ArtifactUploader';
import InvestigationStream from './components/InvestigationStream';
import FindingsDashboard from './components/FindingsDashboard';
import RemediationPanel from './components/RemediationPanel';

type Tab = 'investigate' | 'findings' | 'report';

export default function App() {
  const [sessions, setSessions] = useState<SessionResponse[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>('investigate');
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [sessionsError, setSessionsError] = useState<string | null>(null);
  const [investigating, setInvestigating] = useState(false);
  const [investigateError, setInvestigateError] = useState<string | null>(null);
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const loadSessions = useCallback(() => {
    setSessionsLoading(true);
    setSessionsError(null);
    listSessions()
      .then((data) => setSessions(data.sessions))
      .catch((err: unknown) => {
        setSessionsError(err instanceof Error ? err.message : 'Failed to load sessions');
      })
      .finally(() => setSessionsLoading(false));
  }, []);

  useEffect(() => {
    loadSessions();
  }, [loadSessions, refreshTrigger]);

  const selectedSession = sessions.find((s) => s.id === selectedId) || null;

  const handleInvestigate = async () => {
    if (!selectedId) return;
    setInvestigating(true);
    setInvestigateError(null);
    setActiveTab('investigate');

    try {
      await startInvestigation(selectedId);
    } catch (err: unknown) {
      setInvestigateError(err instanceof Error ? err.message : 'Failed to start investigation');
    } finally {
      setInvestigating(false);
    }
  };

  const handleRefresh = () => {
    setRefreshTrigger((prev) => prev + 1);
    loadSessions();
  };

  const statusBadge = (status: string) => {
    const colors: Record<string, string> = {
      idle: 'bg-gray-100 text-gray-600',
      investigating: 'bg-yellow-100 text-yellow-800',
      complete: 'bg-green-100 text-green-800',
      failed: 'bg-red-100 text-red-800',
    };
    return (
      <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${colors[status] || colors.idle}`}>
        {status}
      </span>
    );
  };

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-72 bg-white border-r border-gray-200 flex flex-col">
        <div className="p-4 border-b border-gray-200">
          <h1 className="text-base font-bold text-gray-900 flex items-center gap-2">
            <span className="text-lg">🔍</span>
            Pipeline Debugger
          </h1>
        </div>

        <div className="p-4 border-b border-gray-200">
          <SessionCreator onCreated={handleRefresh} />
        </div>

        <div className="flex-1 overflow-y-auto">
          <div className="px-4 py-2 border-b border-gray-100">
            <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wider">
              Sessions
            </h2>
          </div>

          {sessionsLoading && sessions.length === 0 && (
            <div className="text-gray-400 text-xs text-center py-4">Loading...</div>
          )}

          {!sessionsLoading && sessionsError && (
            <div className="text-red-500 text-xs text-center py-4 px-2">
              {sessionsError}
            </div>
          )}
          {!sessionsLoading && !sessionsError && sessions.length === 0 && (
            <div className="text-gray-400 text-xs text-center py-4">
              No sessions yet. Create one above.
            </div>
          )}

          {sessions.map((s) => (
            <button
              key={s.id}
              onClick={() => {
                setSelectedId(s.id);
                setActiveTab('investigate');
                setInvestigateError(null);
              }}
              className={`w-full text-left px-4 py-3 border-b border-gray-100 hover:bg-gray-50 transition-colors ${
                selectedId === s.id ? 'bg-blue-50 border-l-2 border-l-blue-500' : ''
              }`}
            >
              <div className="text-sm font-medium text-gray-900 truncate">{s.name}</div>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-xs text-gray-500">{s.pipeline_type}</span>
                {statusBadge(s.status)}
              </div>
              <div className="text-xs text-gray-400 mt-1">
                {s.artifact_count} artifact(s) · {s.finding_count} finding(s)
              </div>
            </button>
          ))}
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 flex flex-col overflow-hidden">
        {/* Top Bar */}
        {selectedSession && (
          <div className="bg-white border-b border-gray-200 px-6 py-3">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-lg font-bold text-gray-900">{selectedSession.name}</h2>
                <div className="flex items-center gap-3 mt-1 text-sm text-gray-500">
                  <span>{selectedSession.pipeline_type}</span>
                  {statusBadge(selectedSession.status)}
                  <span>{selectedSession.description}</span>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={handleInvestigate}
                  disabled={investigating || selectedSession.status === 'investigating'}
                  className="bg-blue-600 text-white px-4 py-2 rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium transition-colors"
                >
                  {investigating || selectedSession.status === 'investigating'
                    ? 'Investigating...'
                    : 'Start Investigation'}
                </button>
                <button
                  onClick={handleRefresh}
                  className="bg-gray-100 text-gray-700 px-3 py-2 rounded-md hover:bg-gray-200 text-sm font-medium transition-colors"
                  title="Refresh"
                >
                  ↻
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Tabs + Content */}
        {selectedSession ? (
          <div className="flex-1 overflow-y-auto">
            {/* Tabs */}
            <div className="bg-white border-b border-gray-200 px-6">
              <nav className="flex gap-6 text-sm">
                {[
                  { id: 'investigate' as Tab, label: 'Investigate' },
                  { id: 'findings' as Tab, label: 'Findings' },
                  { id: 'report' as Tab, label: 'Report' },
                ].map((tab) => (
                  <button
                    key={tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    className={`py-3 border-b-2 transition-colors font-medium ${
                      activeTab === tab.id
                        ? 'border-blue-600 text-blue-600'
                        : 'border-transparent text-gray-500 hover:text-gray-700'
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </nav>
            </div>

            {/* Tab Content */}
            <div className="p-6 space-y-6">
              {investigateError && (
                <div className="bg-red-50 text-red-700 text-sm px-4 py-3 rounded-md border border-red-200">
                  {investigateError}
                </div>
              )}

              {activeTab === 'investigate' && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                  <div>
                    <ArtifactUploader sessionId={selectedId!} onUploaded={handleRefresh} />
                  </div>
                  <div>
                    <InvestigationStream
                      sessionId={selectedId!}
                      active={
                        investigating || selectedSession.status === 'investigating' ||
                        selectedSession.status === 'complete'
                      }
                    />
                  </div>
                </div>
              )}

              {activeTab === 'findings' && (
                <FindingsDashboard sessionId={selectedId!} refreshTrigger={refreshTrigger} />
              )}

              {activeTab === 'report' && (
                <RemediationPanel sessionId={selectedId!} refreshTrigger={refreshTrigger} />
              )}
            </div>
          </div>
        ) : (
          <div className="flex-1 flex items-center justify-center text-gray-400">
            <div className="text-center">
              <div className="text-4xl mb-4">🔍</div>
              <p className="text-lg">Select a session or create a new one</p>
              <p className="text-sm mt-1">Upload artifacts and run an AI-powered investigation</p>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
import React, { useEffect, useRef, useState } from 'react';
import type { StreamEvent } from '../types';
import { subscribeToInvestigation } from '../api/client';

interface Props {
  sessionId: number;
  active: boolean;
}

export default function InvestigationStream({ sessionId, active }: Props) {
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [connected, setConnected] = useState(false);
  const [done, setDone] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!active || !sessionId) return;

    setEvents([]);
    setConnected(false);
    setDone(false);

    const unsubscribe = subscribeToInvestigation(
      sessionId,
      (event) => {
        setEvents((prev) => [...prev, event]);
        if (event.event === 'connected') setConnected(true);
        if (event.event === 'done' || event.event === 'close') setDone(true);
      },
      () => setConnected(false),
      () => setDone(true),
    );

    return unsubscribe;
  }, [sessionId, active]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [events]);

  if (!active) {
    return (
      <div className="text-gray-400 text-center py-12 text-sm">
        Start an investigation to see progress here.
      </div>
    );
  }

  const getStepBadge = (stepType?: string) => {
    const colors: Record<string, string> = {
      hypothesis: 'bg-purple-100 text-purple-800',
      evidence: 'bg-blue-100 text-blue-800',
      validation: 'bg-yellow-100 text-yellow-800',
      root_cause: 'bg-red-100 text-red-800',
      remediation: 'bg-green-100 text-green-800',
      status: 'bg-gray-100 text-gray-800',
    };
    const label = stepType?.replace(/_/g, ' ') || 'step';
    const color = colors[stepType || ''] || 'bg-gray-100 text-gray-800';
    return (
      <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium ${color}`}>
        {label}
      </span>
    );
  };

  return (
    <div className="border border-gray-200 rounded-lg bg-white">
      <div className="flex items-center justify-between px-4 py-2 border-b border-gray-200 bg-gray-50 rounded-t-lg">
        <h3 className="text-sm font-semibold text-gray-700">Investigation Progress</h3>
        <div className="flex items-center gap-2">
          {!done && connected && (
            <span className="flex items-center gap-1 text-xs text-green-600">
              <span className="streaming-dot w-2 h-2 bg-green-500 rounded-full inline-block" />
              Streaming
            </span>
          )}
          {done && (
            <span className="text-xs text-gray-500">Complete</span>
          )}
          {!connected && !done && active && (
            <span className="text-xs text-yellow-600">Connecting...</span>
          )}
        </div>
      </div>

      <div
        ref={scrollRef}
        className="p-4 space-y-2 max-h-96 overflow-y-auto"
      >
        {events.length === 0 && (
          <div className="text-gray-400 text-sm text-center py-8">
            Waiting for investigation events...
          </div>
        )}

        {events.map((evt, idx) => (
          <div key={idx} className="text-sm">
            {evt.event === 'connected' && (
              <div className="text-green-600 text-xs">✓ Connected to investigation stream</div>
            )}

            {evt.event === 'status' && (
              <div className="flex items-start gap-2">
                {getStepBadge('status')}
                <span className="text-gray-700">{evt.message}</span>
              </div>
            )}

            {evt.event === 'step' && (
              <div className="border-l-2 border-blue-300 pl-3 py-1">
                <div className="flex items-center gap-2 mb-1">
                  {getStepBadge(evt.step_type)}
                  <span className="text-xs text-gray-400">
                    Step {evt.step_number}
                  </span>
                </div>
                {(() => {
                  const c = evt.content;
                  if (!c || !c.text) return null;
                  const txt = c.text;
                  const display = typeof txt === 'string'
                    ? txt.slice(0, 500)
                    : JSON.stringify(txt, null, 2).slice(0, 500);
                  return (
                    <pre className="text-xs text-gray-600 whitespace-pre-wrap mt-1 bg-gray-50 p-2 rounded">
                      {String(display)}
                      {String(txt).length > 500 ? '...' : ''}
                    </pre>
                  );
                })()}
              </div>
            )}

            {evt.event === 'error' && (
              <div className="bg-red-50 text-red-700 text-xs px-3 py-2 rounded-md border border-red-200">
                ⚠ {evt.message || 'An error occurred'}
              </div>
            )}

            {evt.event === 'done' && (
              <div className="bg-green-50 text-green-700 text-xs px-3 py-2 rounded-md border border-green-200">
                ✓ {evt.message || 'Investigation complete'}
                {evt.step_count !== undefined && ` — ${evt.step_count} steps`}
                {evt.finding_count !== undefined && `, ${evt.finding_count} findings`}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
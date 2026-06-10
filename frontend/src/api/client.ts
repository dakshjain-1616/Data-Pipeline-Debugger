/** API client — all endpoints + SSE helper. */

import type {
  SessionCreate,
  SessionResponse,
  ArtifactResponse,
  InvestigationStepResponse,
  FindingResponse,
  ReportResponse,
  StreamEvent,
} from '../types';

const API_BASE = '/api';

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers as Record<string, string> },
    ...options,
  });

  if (!res.ok) {
    const detail = await res.text().catch(() => 'Unknown error');
    throw new Error(`HTTP ${res.status}: ${detail}`);
  }

  if (res.status === 204) return undefined as unknown as T;
  return res.json();
}

// ── Sessions ────────────────────────────────────────────────

export function createSession(data: SessionCreate): Promise<SessionResponse> {
  return request<SessionResponse>('/sessions', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export function listSessions(): Promise<{ sessions: SessionResponse[] }> {
  return request('/sessions');
}

export function getSession(id: number): Promise<SessionResponse> {
  return request(`/sessions/${id}`);
}

// ── Artifacts ────────────────────────────────────────────────

export async function uploadArtifact(
  sessionId: number,
  name: string,
  fileType: string,
  content: string,
  file?: File,
): Promise<ArtifactResponse> {
  if (file) {
    // Use form data for file upload
    const formData = new FormData();
    formData.append('file', file);
    formData.append('name', name);
    formData.append('file_type', fileType);
    formData.append('content', '');

    const res = await fetch(`${API_BASE}/sessions/${sessionId}/artifacts`, {
      method: 'POST',
      body: formData,
    });

    if (!res.ok) {
      const detail = await res.text().catch(() => 'Upload failed');
      throw new Error(`HTTP ${res.status}: ${detail}`);
    }

    return res.json();
  }

  return request<ArtifactResponse>(`/sessions/${sessionId}/artifacts`, {
    method: 'POST',
    body: JSON.stringify({ name, file_type: fileType, content }),
  });
}

export function deleteArtifact(
  sessionId: number,
  artifactId: number,
): Promise<void> {
  return request<void>(`/sessions/${sessionId}/artifacts/${artifactId}`, {
    method: 'DELETE',
  });
}

// ── Investigation ────────────────────────────────────────────

export function startInvestigation(sessionId: number): Promise<{ status: string; session_id: number }> {
  return request(`/sessions/${sessionId}/investigate`, {
    method: 'POST',
  });
}

export function getInvestigationSteps(
  sessionId: number,
): Promise<InvestigationStepResponse[]> {
  return request(`/sessions/${sessionId}/investigation/steps`);
}

export function getFindings(sessionId: number): Promise<FindingResponse[]> {
  return request(`/sessions/${sessionId}/findings`);
}

export function getReport(sessionId: number): Promise<ReportResponse> {
  return request(`/sessions/${sessionId}/report`);
}

// ── SSE ─────────────────────────────────────────────────────

export function subscribeToInvestigation(
  sessionId: number,
  onEvent: (event: StreamEvent) => void,
  onError?: (err: Error) => void,
  onClose?: () => void,
): () => void {
  const url = `${API_BASE}/sessions/${sessionId}/investigation/stream`;
  const eventSource = new EventSource(url);

  eventSource.onmessage = (msg) => {
    try {
      const data = JSON.parse(msg.data) as StreamEvent;
      onEvent(data);

      if (data.event === 'close' || data.event === 'error') {
        eventSource.close();
        if (data.event === 'close' && onClose) onClose();
      }
    } catch {
      // keepalive comments or malformed data
    }
  };

  eventSource.onerror = () => {
    if (onError) onError(new Error('SSE connection error'));
    eventSource.close();
    if (onClose) onClose();
  };

  return () => {
    eventSource.close();
  };
}
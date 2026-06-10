import React, { useState } from 'react';
import type { PipelineType, SessionCreate } from '../types';
import { createSession } from '../api/client';

const PIPELINE_TYPES: { value: PipelineType; label: string }[] = [
  { value: 'airflow', label: 'Apache Airflow' },
  { value: 'dbt', label: 'dbt' },
  { value: 'spark', label: 'Apache Spark' },
  { value: 'kafka', label: 'Apache Kafka' },
  { value: 'flink', label: 'Apache Flink' },
  { value: 'dagster', label: 'Dagster' },
  { value: 'custom_etl', label: 'Custom ETL' },
];

interface Props {
  onCreated: () => void;
}

export default function SessionCreator({ onCreated }: Props) {
  const [name, setName] = useState('');
  const [pipelineType, setPipelineType] = useState<PipelineType>('airflow');
  const [description, setDescription] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Session name is required');
      return;
    }
    setLoading(true);
    setError(null);

    try {
      const data: SessionCreate = {
        name: name.trim(),
        pipeline_type: pipelineType,
        description: description.trim(),
      };
      await createSession(data);
      setName('');
      setPipelineType('airflow');
      setDescription('');
      onCreated();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to create session');
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <h2 className="text-lg font-semibold text-gray-800">New Debug Session</h2>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Session Name
        </label>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g., Order Pipeline Failure - June 10"
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
          disabled={loading}
        />
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Pipeline Type
        </label>
        <select
          value={pipelineType}
          onChange={(e) => setPipelineType(e.target.value as PipelineType)}
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
          disabled={loading}
        >
          {PIPELINE_TYPES.map((pt) => (
            <option key={pt.value} value={pt.value}>
              {pt.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Description (optional)
        </label>
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Describe the issue you're investigating..."
          rows={3}
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
          disabled={loading}
        />
      </div>

      {error && (
        <div className="bg-red-50 text-red-700 text-sm px-3 py-2 rounded-md border border-red-200">
          {error}
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        className="w-full bg-blue-600 text-white py-2 px-4 rounded-md hover:bg-blue-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium transition-colors"
      >
        {loading ? 'Creating...' : 'Create Session'}
      </button>
    </form>
  );
}
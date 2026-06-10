import React, { useState, useRef } from 'react';
import type { FileType } from '../types';
import { uploadArtifact } from '../api/client';

const FILE_TYPE_OPTIONS: { value: FileType; label: string }[] = [
  { value: 'log', label: 'Log File' },
  { value: 'schema', label: 'Schema Definition' },
  { value: 'trace', label: 'Execution Trace' },
  { value: 'dataset', label: 'Sample Dataset' },
];

interface Props {
  sessionId: number;
  onUploaded: () => void;
}

export default function ArtifactUploader({ sessionId, onUploaded }: Props) {
  const [name, setName] = useState('');
  const [fileType, setFileType] = useState<FileType>('log');
  const [pasteContent, setPasteContent] = useState('');
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<'paste' | 'file'>('paste');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!name.trim()) {
      setError('Artifact name is required');
      return;
    }

    if (mode === 'paste' && !pasteContent.trim()) {
      setError('Please enter content or paste data');
      return;
    }

    if (mode === 'file' && !selectedFile) {
      setError('Please select a file');
      return;
    }

    setLoading(true);
    setError(null);

    try {
      if (mode === 'file' && selectedFile) {
        const content = await selectedFile.text();
        if (content.length === 0) {
          throw new Error('File is empty');
        }
        await uploadArtifact(sessionId, name.trim(), fileType, content, selectedFile);
      } else {
        await uploadArtifact(sessionId, name.trim(), fileType, pasteContent);
      }

      setName('');
      setPasteContent('');
      setSelectedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      onUploaded();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setLoading(false);
    }
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setSelectedFile(file);
    if (file && !name.trim()) {
      setName(file.name);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <h2 className="text-lg font-semibold text-gray-800">Upload Artifact</h2>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Artifact Name
        </label>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g., dag_run.log"
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
          disabled={loading}
        />
      </div>

      <div>
        <label className="block text-sm font-medium text-gray-700 mb-1">
          Type
        </label>
        <select
          value={fileType}
          onChange={(e) => setFileType(e.target.value as FileType)}
          className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm"
          disabled={loading}
        >
          {FILE_TYPE_OPTIONS.map((ft) => (
            <option key={ft.value} value={ft.value}>
              {ft.label}
            </option>
          ))}
        </select>
      </div>

      <div className="flex gap-2">
        <button
          type="button"
          onClick={() => setMode('paste')}
          className={`px-3 py-1.5 text-xs font-medium rounded-md ${
            mode === 'paste'
              ? 'bg-blue-600 text-white'
              : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Paste Content
        </button>
        <button
          type="button"
          onClick={() => setMode('file')}
          className={`px-3 py-1.5 text-xs font-medium rounded-md ${
            mode === 'file'
              ? 'bg-blue-600 text-white'
              : 'bg-gray-100 text-gray-700 hover:bg-gray-200'
          }`}
        >
          Upload File
        </button>
      </div>

      {mode === 'paste' ? (
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            Content
          </label>
          <textarea
            value={pasteContent}
            onChange={(e) => setPasteContent(e.target.value)}
            placeholder="Paste log content, JSON schema, trace output, or sample data..."
            rows={8}
            className="w-full px-3 py-2 border border-gray-300 rounded-md shadow-sm focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-blue-500 text-sm font-mono"
            disabled={loading}
          />
        </div>
      ) : (
        <div>
          <label className="block text-sm font-medium text-gray-700 mb-1">
            File
          </label>
          <input
            ref={fileInputRef}
            type="file"
            onChange={handleFileChange}
            className="w-full text-sm text-gray-600 file:mr-4 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-sm file:font-medium file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100"
            disabled={loading}
          />
          {selectedFile && (
            <p className="text-xs text-gray-500 mt-1">
              {selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)
            </p>
          )}
        </div>
      )}

      {error && (
        <div className="bg-red-50 text-red-700 text-sm px-3 py-2 rounded-md border border-red-200">
          {error}
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        className="w-full bg-green-600 text-white py-2 px-4 rounded-md hover:bg-green-700 disabled:opacity-50 disabled:cursor-not-allowed text-sm font-medium transition-colors"
      >
        {loading ? 'Uploading...' : 'Upload Artifact'}
      </button>
    </form>
  );
}
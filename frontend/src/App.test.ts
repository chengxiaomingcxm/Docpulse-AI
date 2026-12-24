// @vitest-environment jsdom
import { act, createElement } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import App from './App';
import type { BatchUploadItem } from './types';

const mocks = vi.hoisted(() => ({
  status: vi.fn(), upload: vi.fn(), intake: vi.fn(),
}));
vi.mock('./lib/api', () => ({ api: {
  getSystemStatus: async () => ({}), listTemplates: async () => [],
  getDemoCatalog: async () => [], listDocuments: async () => [],
  getAnalyticsOverview: async () => ({}), batchProgress: mocks.status,
  uploadBatch: mocks.upload,
} }));
vi.mock('./components/Header', () => ({ Header: () => null }));
vi.mock('./components/IntakeView', () => ({ IntakeView: (props: unknown) => {
  mocks.intake(props);
  return null;
} }));
vi.mock('./i18n', () => {
  const locale = { locale: 'zh', t: (key: string) => key };
  return { useI18n: () => locale };
});

it('recovers accepted jobs after remount without re-uploading files', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  const props = () => mocks.intake.mock.calls.at(-1)![0];
  const host = document.createElement('div');
  let root = createRoot(host);
  const files = Array.from({length: 20}, (_,i) => new File(['test'], String(i)));
  const rows = files.map(file => ({ document_id: 'doc_' + file.name, filename: file.name }));
  mocks.upload.mockImplementation(async (id: string) => {
    expect(sessionStorage.getItem('docpulse.batch.v2')).toBe(id);
  });
  mocks.status.mockResolvedValue(rows.map(r => ({ ...r, stage: 'rendering', progress: 20 })));
  try {
    await act(() => root.render(createElement(App)));
    await act(async () => { await props().onUploadFiles(files, 'tpl_bill_of_lading', 'demo'); });
    expect(props().batchQueue).toHaveLength(20);
    expect(mocks.upload.mock.calls[0][1]).toEqual(files);
    await act(() => root.unmount());
    mocks.status.mockResolvedValue(rows.map(r => ({ ...r, stage: 'completed', progress: 100 })));
    root = createRoot(host);
    await act(() => root.render(createElement(App)));
    expect(props().batchQueue).toHaveLength(20);
    expect(props().batchQueue.every((q: BatchUploadItem) => q.status === 'done')).toBe(true);
    expect(mocks.upload).toHaveBeenCalledTimes(1);
  } finally {
    await act(() => root.unmount());
    sessionStorage.clear();
    vi.unstubAllGlobals();
  }
});

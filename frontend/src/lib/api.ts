import type {
  AnalyticsOverview,
  AsyncUploadAccepted,
  DemoSampleInfo,
  DocumentAskResponse,
  DocumentDetail,
  DocumentJobStatus,
  DocumentListItem,
  ExportFormat,
  QAHistoryMessage,
  ReviewAction,
  ReviewFieldPatch,
  SelectableProvider,
  SystemStatus,
  Template,
  TemplatePayload,
  WebhookLogItem,
} from '../types';

import { getByokHeaders } from './byok';

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const data = await res.clone().json();
    if (typeof data?.detail === 'string') return data.detail;
    return JSON.stringify(data);
  } catch {
    const text = await res.text();
    return text || `请求失败 (${res.status})`;
  }
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const isFormData = options?.body instanceof FormData;
  const res = await fetch(url, {
    ...options,
    headers: {
      ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
      ...getByokHeaders(),
      ...(options?.headers ?? {}),
    },
  });

  if (!res.ok) {
    throw new Error(await parseErrorMessage(res));
  }

  if (res.status === 204) {
    return undefined as T;
  }

  return res.json() as Promise<T>;
}

export const api = {
  getSystemStatus: () => request<SystemStatus>('/api/health'),
  listTemplates: () => request<Template[]>('/api/templates'),
  getDemoCatalog: (lang: 'zh' | 'en' = 'zh') =>
    request<DemoSampleInfo[]>(`/api/documents/demo-catalog?lang=${lang}`),
  listDocuments: (lang?: 'zh' | 'en') =>
    request<DocumentListItem[]>(lang ? `/api/documents?lang=${lang}` : '/api/documents'),
  getDocument: (id: string) => request<DocumentDetail>(`/api/documents/${id}`),

  uploadDocument: (file: File, templateId: string, provider: SelectableProvider) => {
    const form = new FormData();
    form.append('file', file);
    form.append('template_id', templateId);
    form.append('provider', provider);
    return request<DocumentDetail>('/api/documents/upload', {
      method: 'POST',
      body: form,
    });
  },

  uploadBatch: async (id: string, files: File[], templateId: string, provider: SelectableProvider) => {
    const session = await fetch('/api/documents/session/start', { cache: 'no-store' });
    if (!session.ok) throw new Error(await parseErrorMessage(session));
    const form = new FormData();
    for (const file of files) form.append('files', file);
    form.append('template_id', templateId);
    form.append('provider', provider);
    return request<{ batch_id: string }>(`/api/documents/batch/${id}`, { method: 'POST', body: form });
  },

  batchProgress: (id: string) =>
    request<(DocumentJobStatus & { starts: number; gemini_requests: number })[]>(
      `/api/documents/batch/${id}/progress`, { cache: 'no-store' }
    ),

  uploadDocumentAsync: (file: File, templateId: string, provider: SelectableProvider) => {
    const form = new FormData();
    form.append('file', file);
    form.append('template_id', templateId);
    form.append('provider', provider);
    return request<AsyncUploadAccepted>('/api/documents/upload-async', {
      method: 'POST',
      body: form,
    });
  },

  getDocumentStatus: (documentId: string) =>
    request<DocumentJobStatus>(`/api/documents/${documentId}/status`),

  loadDemoSample: (
    sampleKey: string,
    provider: SelectableProvider = 'demo',
    lang: 'zh' | 'en' = 'zh'
  ) =>
    request<DocumentDetail>(
      `/api/documents/demo/${encodeURIComponent(sampleKey)}?provider=${encodeURIComponent(provider)}&lang=${lang}`,
      { method: 'POST' }
    ),

  reExtractDocument: (
    documentId: string,
    provider: SelectableProvider,
    templateId?: string
  ) =>
    request<DocumentDetail>(`/api/documents/${documentId}/re-extract`, {
      method: 'POST',
      body: JSON.stringify({
        provider,
        ...(templateId ? { template_id: templateId } : {}),
      }),
    }),

  deleteDocument: (documentId: string) =>
    request<void>(`/api/documents/${documentId}`, { method: 'DELETE' }),

  submitReview: (
    documentId: string,
    payload: {
      fields: ReviewFieldPatch[];
      action: ReviewAction;
      reviewer_note: string;
    }
  ) =>
    request<DocumentDetail>(`/api/documents/${documentId}/review`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  resetReview: (documentId: string) =>
    request<DocumentDetail>(`/api/documents/${documentId}/reset-review`, {
      method: 'POST',
    }),

  askDocument: (
    documentId: string,
    payload: {
      question: string;
      history: QAHistoryMessage[];
      provider: SelectableProvider;
      lang: 'zh' | 'en';
    },
    signal?: AbortSignal
  ) =>
    request<DocumentAskResponse>(`/api/documents/${documentId}/ask`, {
      method: 'POST',
      signal,
      body: JSON.stringify(payload),
    }),

  createTemplate: (payload: TemplatePayload) =>
    request<Template>('/api/templates', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateTemplate: (templateId: string, payload: Partial<TemplatePayload>) =>
    request<Template>(`/api/templates/${templateId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  deleteTemplate: (templateId: string) =>
    request<void>(`/api/templates/${templateId}`, { method: 'DELETE' }),

  downloadExport: async (
    documentIds: string[],
    format: ExportFormat,
    includeAudit = true,
    allowDraft = false
  ) => {
    const res = await fetch('/api/exports/download', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        document_ids: documentIds,
        format,
        include_audit: includeAudit,
        allow_draft: allowDraft,
        lang: document.documentElement.lang === 'en' ? 'en' : 'zh',
      }),
    });
    if (!res.ok) {
      throw new Error(await parseErrorMessage(res));
    }
    const blob = await res.blob();
    const disposition = res.headers.get('Content-Disposition') ?? '';
    const match = disposition.match(/filename="([^"]+)"/);
    const filename = match?.[1] ?? `docpulse_export.${format === 'ledger' ? 'xlsx' : format}`;

    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  getWebhookPreview: (documentId: string) =>
    request<Record<string, unknown>>(`/api/exports/webhook-preview/${documentId}`),

  pushWebhook: (
    documentId: string,
    targetUrl: string,
    simulate: boolean,
    signingSecret = ''
  ) =>
    request<WebhookLogItem>('/api/exports/webhook', {
      method: 'POST',
      body: JSON.stringify({
        document_id: documentId,
        target_url: targetUrl,
        simulate,
        signing_secret: signingSecret,
      }),
    }),

  retryWebhook: (logId: string, signingSecret = '') =>
    request<WebhookLogItem>(
      `/api/exports/webhook/${encodeURIComponent(logId)}/retry`,
      {
        method: 'POST',
        body: JSON.stringify({ signing_secret: signingSecret }),
      }
    ),

  listWebhookLogs: (documentId?: string) =>
    request<WebhookLogItem[]>(
      documentId
        ? `/api/exports/webhook-logs?document_id=${encodeURIComponent(documentId)}`
        : '/api/exports/webhook-logs'
    ),

  getAnalyticsOverview: (lang?: 'zh' | 'en') =>
    request<AnalyticsOverview>(
      lang ? `/api/analytics/overview?lang=${lang}` : '/api/analytics/overview'
    ),
};

import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, X } from 'lucide-react';
import { AnalyticsView } from './components/AnalyticsView';
import { Header } from './components/Header';
import { IntakeView } from './components/IntakeView';
import { TemplatesView } from './components/TemplatesView';
import { WorkbenchView } from './components/WorkbenchView';
import { useI18n } from './i18n';
import { api } from './lib/api';
import type {
  AnalyticsOverview,
  BatchUploadItem,
  DemoSampleInfo,
  DocumentDetail,
  DocumentListItem,
  ExportFormat,
  NavTab,
  ReviewAction,
  ReviewFieldPatch,
  SelectableProvider,
  SystemStatus,
  Template,
  TemplatePayload,
} from './types';

function App() {
  const { locale, t } = useI18n();

  const [activeNav, setActiveNav] = useState<NavTab>('workspace');
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [templates, setTemplates] = useState<Template[]>([]);
  const [demoCatalog, setDemoCatalog] = useState<DemoSampleInfo[]>([]);
  const [documents, setDocuments] = useState<DocumentListItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null);
  const [activeDoc, setActiveDoc] = useState<DocumentDetail | null>(null);

  const [refreshing, setRefreshing] = useState(false);
  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [batchQueue, setBatchQueue] = useState<BatchUploadItem[]>([]);
  const [reExtracting, setReExtracting] = useState(false);
  const [savingReview, setSavingReview] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const showToast = useCallback((msg: string) => {
    setToastMessage(msg);
    window.setTimeout(() => {
      setToastMessage((cur) => (cur === msg ? null : cur));
    }, 3200);
  }, []);

  const loadWorkspaceData = useCallback(async () => {
    setRefreshing(true);
    try {
      const [sys, tpls, catalog, docs, overview] = await Promise.all([
        api.getSystemStatus(),
        api.listTemplates(),
        api.getDemoCatalog(locale),
        api.listDocuments(locale),
        api.getAnalyticsOverview(locale),
      ]);
      setStatus(sys);
      setTemplates(tpls);
      setDemoCatalog(catalog);
      setDocuments(docs);
      setAnalytics(overview);
      setErrorMessage(null);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errBackendOffline'));
    } finally {
      setRefreshing(false);
    }
  }, [locale, t]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  // 单文件直接进工作台；多文件走批量队列并逐个更新进度
  const handleUploadFiles = async (
    files: File[],
    templateId: string,
    provider: SelectableProvider
  ) => {
    setErrorMessage(null);

    if (files.length === 1) {
      const file = files[0];
      setBusyMessage(t('busyUploading', { name: file.name }));
      try {
        const detail = await api.uploadDocument(file, templateId, provider);
        setActiveDoc(detail);
        void loadWorkspaceData();
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : t('errUploadFailed'));
      } finally {
        setBusyMessage(null);
      }
      return;
    }

    const queueItems: BatchUploadItem[] = files.map((file, idx) => ({
      id: `${Date.now()}_${idx}_${file.name}`,
      filename: file.name,
      status: 'queued',
    }));
    setBatchQueue(queueItems);

    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const itemId = queueItems[i].id;
      setBatchQueue((prev) =>
        prev.map((q) => (q.id === itemId ? { ...q, status: 'uploading' } : q))
      );
      try {
        const detail = await api.uploadDocument(file, templateId, provider);
        setBatchQueue((prev) =>
          prev.map((q) =>
            q.id === itemId
              ? { ...q, status: 'done', documentId: detail.id }
              : q
          )
        );
      } catch (err) {
        setBatchQueue((prev) =>
          prev.map((q) =>
            q.id === itemId
              ? {
                  ...q,
                  status: 'error',
                  error: err instanceof Error ? err.message : t('errUploadFailed'),
                }
              : q
          )
        );
      }
    }

    void loadWorkspaceData();
  };

  const handleLoadDemo = async (sampleKey: string, provider: SelectableProvider) => {
    setBusyMessage(t('busyLoadingDemo'));
    setErrorMessage(null);
    try {
      const detail = await api.loadDemoSample(sampleKey, provider, locale);
      setActiveDoc(detail);
      void loadWorkspaceData();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errLoadDemoFailed'));
    } finally {
      setBusyMessage(null);
    }
  };

  const handleOpenDocument = async (documentId: string) => {
    setBusyMessage(t('busyOpening'));
    setErrorMessage(null);
    try {
      const detail = await api.getDocument(documentId);
      setActiveNav('workspace');
      setActiveDoc(detail);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errOpenFailed'));
    } finally {
      setBusyMessage(null);
    }
  };

  const handleDeleteDocument = async (documentId: string) => {
    setErrorMessage(null);
    try {
      await api.deleteDocument(documentId);
      setDocuments((prev) => prev.filter((d) => d.id !== documentId));
      if (activeDoc?.id === documentId) {
        setActiveDoc(null);
      }
      void loadWorkspaceData();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errDeleteFailed'));
    }
  };

  const handleReExtract = async (provider: SelectableProvider) => {
    if (!activeDoc) return;
    setReExtracting(true);
    setErrorMessage(null);
    try {
      const updated = await api.reExtractDocument(activeDoc.id, provider);
      setActiveDoc(updated);
      void loadWorkspaceData();
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errReExtractFailed'));
    } finally {
      setReExtracting(false);
    }
  };

  const handleSubmitReview = async (payload: {
    fields: ReviewFieldPatch[];
    action: ReviewAction;
    reviewer_note: string;
  }) => {
    if (!activeDoc) return;
    setSavingReview(true);
    setErrorMessage(null);
    try {
      const updated = await api.submitReview(activeDoc.id, payload);
      setActiveDoc(updated);
      void loadWorkspaceData();

      if (payload.action === 'approve') showToast(t('toastApproved'));
      else if (payload.action === 'reject') showToast(t('toastRejected'));
      else if (payload.action === 'reopen') showToast(t('toastReopened'));
      else showToast(t('toastDraftSaved'));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errReviewFailed'));
    } finally {
      setSavingReview(false);
    }
  };

  const handleResetReview = async () => {
    if (!activeDoc) return;
    setSavingReview(true);
    setErrorMessage(null);
    try {
      const updated = await api.resetReview(activeDoc.id);
      setActiveDoc(updated);
      void loadWorkspaceData();
      showToast(t('toastResetDone'));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errResetFailed'));
    } finally {
      setSavingReview(false);
    }
  };

  const handleExportDocuments = async (
    documentIds: string[],
    format: ExportFormat
  ) => {
    if (documentIds.length === 0) return;
    setExporting(true);
    setErrorMessage(null);
    try {
      await api.downloadExport(documentIds, format, true);
      showToast(t('toastExportDone'));
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errExportFailed'));
    } finally {
      setExporting(false);
    }
  };

  const handleCreateTemplate = async (payload: TemplatePayload) => {
    setErrorMessage(null);
    try {
      const created = await api.createTemplate(payload);
      await loadWorkspaceData();
      showToast(t('toastTplCreated'));
      return created;
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Create template failed');
      return null;
    }
  };

  const handleUpdateTemplate = async (
    templateId: string,
    payload: TemplatePayload
  ) => {
    setErrorMessage(null);
    try {
      const updated = await api.updateTemplate(templateId, payload);
      await loadWorkspaceData();
      showToast(t('toastTplUpdated'));
      return updated;
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Update template failed');
      return null;
    }
  };

  const handleDeleteTemplate = async (templateId: string) => {
    setErrorMessage(null);
    try {
      await api.deleteTemplate(templateId);
      await loadWorkspaceData();
      showToast(t('toastTplDeleted'));
      return true;
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : 'Delete template failed');
      return false;
    }
  };

  return (
    <div
      className={
        activeDoc
          ? 'h-screen overflow-hidden flex flex-col bg-slate-50 text-slate-900'
          : 'min-h-screen flex flex-col bg-slate-50 text-slate-900'
      }
    >
      <Header
        status={status}
        activeNav={activeNav}
        inWorkbench={Boolean(activeDoc)}
        templateCount={templates.length}
        onSelectNav={setActiveNav}
        onBackHome={() => setActiveDoc(null)}
        onRefresh={() => void loadWorkspaceData()}
        refreshing={refreshing}
      />

      {errorMessage && (
        <div className="bg-rose-50 border-b border-rose-200 px-4 py-2.5 text-xs text-rose-700 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{errorMessage}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMessage(null)}
            className="p-1 rounded hover:bg-rose-100 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {toastMessage && (
        <div className="fixed bottom-5 left-1/2 -translate-x-1/2 z-50 flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-900 text-white text-xs font-medium shadow-lg border border-slate-700">
          <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{toastMessage}</span>
        </div>
      )}

      {activeDoc ? (
        <WorkbenchView
          document={activeDoc}
          status={status}
          reExtracting={reExtracting}
          savingReview={savingReview}
          exporting={exporting}
          onReExtract={handleReExtract}
          onSubmitReview={handleSubmitReview}
          onResetReview={handleResetReview}
          onExportDocument={(fmt) => handleExportDocuments([activeDoc.id], fmt)}
          onWebhookDelivered={() => {
            showToast(t('toastWebhookSent'));
            void loadWorkspaceData();
          }}
        />
      ) : activeNav === 'templates' ? (
        <TemplatesView
          templates={templates}
          onCreateTemplate={handleCreateTemplate}
          onUpdateTemplate={handleUpdateTemplate}
          onDeleteTemplate={handleDeleteTemplate}
        />
      ) : activeNav === 'analytics' ? (
        <AnalyticsView
          analytics={analytics}
          onGoToWorkspace={() => setActiveNav('workspace')}
        />
      ) : (
        <IntakeView
          status={status}
          templates={templates}
          demoCatalog={demoCatalog}
          documents={documents}
          busyMessage={busyMessage}
          batchQueue={batchQueue}
          exporting={exporting}
          onUploadFiles={handleUploadFiles}
          onClearBatchQueue={() => setBatchQueue([])}
          onLoadDemo={handleLoadDemo}
          onOpenDocument={handleOpenDocument}
          onDeleteDocument={handleDeleteDocument}
          onExportDocuments={handleExportDocuments}
        />
      )}
    </div>
  );
}

export default App;

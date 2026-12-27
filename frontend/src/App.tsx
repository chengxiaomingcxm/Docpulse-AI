import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, Loader2, RefreshCw, X } from 'lucide-react';
import { AnalyticsView } from './components/AnalyticsView';
import { ApiIntegrationModal } from './components/ApiIntegrationModal';
import { ByokModal } from './components/ByokModal';
import { Header } from './components/Header';
import { IntakeView } from './components/IntakeView';
import { TemplatesView } from './components/TemplatesView';
import { WorkbenchView } from './components/WorkbenchView';
import { useI18n } from './i18n';
import { api } from './lib/api';
import { loadByokConfig, saveByokConfig } from './lib/byok';
import type {
  AnalyticsOverview,
  BatchUploadItem,
  DemoSampleInfo,
  DocumentDetail,
  DocumentJobStatus,
  DocumentListItem,
  ExportFormat,
  NavTab,
  ReviewAction,
  ReviewFieldPatch,
  RuntimeByokConfig,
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
  const [wakingUp, setWakingUp] = useState(false);
  const [wakeupAttempt, setWakeupAttempt] = useState(0);
  const [busyMessage, setBusyMessage] = useState<string | null>(null);
  const [batchId, setBatchId] = useState(() => {
    try {
      const id = sessionStorage.getItem('docpulse.batch.v2') ?? '';
      return /^[a-f0-9]{32}$/.test(id) ? id : '';
    } catch { return ''; }
  });
  const [sending, setSending] = useState(false);
  const [batchQueue, setBatchQueue] = useState<BatchUploadItem[]>([]);
  const [retryBatch, setRetryBatch] = useState(0);
  const [batchNotice, setBatchNotice] = useState('');
  const clearBatch = () => {
    try { sessionStorage.removeItem('docpulse.batch.v2'); } catch { /* private mode */ }
    setBatchId('');
    setBatchQueue([]);
    setBatchNotice('');
  };
  const [reExtracting, setReExtracting] = useState(false);
  const [savingReview, setSavingReview] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [byokConfig, setByokConfig] = useState<RuntimeByokConfig | null>(() => loadByokConfig());
  const [showByokModal, setShowByokModal] = useState(false);
  const [showApiModal, setShowApiModal] = useState(false);
  const [asyncJob, setAsyncJob] = useState<DocumentJobStatus | null>(null);

  const initialReadyRef = useRef(false);
  const loadSeqRef = useRef(0);
  const MAX_WAKEUP_RETRIES = 6;

  const showToast = useCallback((msg: string) => {
    setToastMessage(msg);
    window.setTimeout(() => {
      setToastMessage((cur) => (cur === msg ? null : cur));
    }, 3200);
  }, []);

  const loadWorkspaceData = useCallback(async ({ preserveError = false } = {}) => {
    const seq = ++loadSeqRef.current;
    setRefreshing(true);
    if (!preserveError) setErrorMessage(null);

    const maxAttempts = initialReadyRef.current ? 1 : MAX_WAKEUP_RETRIES;
    for (let attempt = 1; attempt <= maxAttempts; attempt++) {
      if (loadSeqRef.current !== seq) return;
      try {
        const [sys, tpls, catalog, docs, overview] = await Promise.all([
          api.getSystemStatus(),
          api.listTemplates(),
          api.getDemoCatalog(locale),
          api.listDocuments(locale),
          api.getAnalyticsOverview(locale),
        ]);
        if (loadSeqRef.current !== seq) return;
        initialReadyRef.current = true;
        setStatus(sys);
        setTemplates(tpls);
        setDemoCatalog(catalog);
        setDocuments(docs);
        setAnalytics(overview);
        setWakingUp(false);
        setWakeupAttempt(0);
        setRefreshing(false);
        return;
      } catch (err) {
        if (loadSeqRef.current !== seq) return;
        const canRetry = !initialReadyRef.current && attempt < maxAttempts;
        if (canRetry) {
          setWakingUp(true);
          setWakeupAttempt(attempt);
          const delayMs = Math.min(2500 + (attempt - 1) * 500, 4500);
          await new Promise((resolve) => window.setTimeout(resolve, delayMs));
          continue;
        }
        setWakingUp(false);
        setWakeupAttempt(0);
        setErrorMessage(prev => preserveError && prev ? prev : err instanceof Error ? err.message : t('errBackendOffline'));
        setRefreshing(false);
        return;
      }
    }
  }, [locale, t]);

  useEffect(() => {
    void loadWorkspaceData();
    return () => {
      loadSeqRef.current += 1;
    };
  }, [loadWorkspaceData]);

  useEffect(() => {
    if (!sending) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = true; };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [sending]);

  // Remounts only read the server manifest, including when the POST response was lost.
  useEffect(() => {
    if (!batchId || sending) return;
    let cancelled = false;
    let timer: number;
    let failures = 0;
    const poll = async () => {
      try {
        const rows = await api.batchProgress(batchId);
        if (cancelled) return;
        failures = 0;
        setBatchNotice('');
        setBatchQueue(rows.map(st => ({
          id: st.document_id, documentId: st.document_id, filename: st.filename,
          templateId: st.template_id, progress: st.progress, starts: st.starts,
          geminiRequests: st.gemini_requests,
          routedTemplateName: st.template_name, autoClassified: st.auto_classified,
          status: st.status === 'failed' ? 'error' : st.stage === 'completed' ? 'done' : 'uploading',
          error: st.error_message ?? undefined,
        })));
        if (rows.every(st => st.stage === 'completed' || st.stage === 'failed')) return;
      } catch (err) {
        if (cancelled) return;
        if (++failures >= 5) {
          setBatchNotice((err instanceof Error ? err.message : '') +
            (locale === 'zh' ? '。未重新提交，请刷新重查或清空队列。' : ' No resubmission. Refresh or clear queue.'));
          setBatchQueue(items => items.map(item => item.status === 'uploading'
            ? { ...item, status: 'unknown' } : item));
          return;
        }
        setBatchNotice(locale === 'zh' ? '暂时无法获取进度，正在重试…' : 'Retrying progress check…');
      }
      if (!cancelled) timer = window.setTimeout(poll, 1500);
    };
    void poll();
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [batchId, sending, locale, retryBatch]);

  const batchFinished = batchQueue.length > 0 && batchQueue.every(q => ['done', 'error'].includes(q.status));
  useEffect(() => {
    if (batchFinished) void loadWorkspaceData({ preserveError: true });
  }, [batchFinished, loadWorkspaceData]);

  const handleUploadFiles = async (
    files: File[],
    templateId: string,
    provider: SelectableProvider
  ) => {
    setErrorMessage(null);

    if (files.length === 1) {
      const file = files[0];
      setBusyMessage(t('busyUploading', { name: file.name }));
      setAsyncJob({
        document_id: '',
        filename: file.name,
        status: 'processing',
        stage: 'rendering',
        progress: 12,
        template_id: templateId,
        template_name: '',
        auto_classified: templateId === 'auto',
        classification_confidence: null,
        error_message: null,
      });
      try {
        const accepted = await api.uploadDocumentAsync(file, templateId, provider);
        const docId = accepted.document_id;
        // 轮询后台分步处理进度（最长等待 120s）
        let finalStatus: DocumentJobStatus | null = null;
        for (let tick = 0; tick < 240; tick++) {
          const st = await api.getDocumentStatus(docId);
          setAsyncJob(st);
          if (st.status === 'failed') {
            throw new Error(st.error_message || t('errUploadFailed'));
          }
          if (st.status === 'reviewing' || st.status === 'approved' || st.stage === 'completed') {
            finalStatus = st;
            break;
          }
          await new Promise((resolve) => window.setTimeout(resolve, 450));
        }
        if (!finalStatus) {
          throw new Error(t('errUploadFailed'));
        }
        const detail = await api.getDocument(docId);
        setActiveDoc(detail);
      } catch (err) {
        setErrorMessage(err instanceof Error ? err.message : t('errUploadFailed'));
      } finally {
        setBusyMessage(null);
        setAsyncJob(null);
        void loadWorkspaceData({ preserveError: true });
      }
      return;
    }

    const id = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      n => n.toString(16).padStart(2, '0')).join('');
    try { sessionStorage.setItem('docpulse.batch.v2', id); }
    catch { setErrorMessage(locale === 'zh' ? '浏览器存储不可用，刷新后无法恢复队列' : 'Storage disabled. Keep this tab open.'); }
    setSending(true);
    setBatchId(id);
    setBatchNotice('');
    setBatchQueue(files.map((file, i) => ({ id: String(i), filename: file.name, status: 'uploading' })));
    try {
      await api.uploadBatch(id, files, templateId, provider);
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errUploadFailed'));
    } finally {
      setSending(false);
    }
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
      setBatchQueue(items => items.filter(item => item.documentId !== documentId));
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
      void loadWorkspaceData({ preserveError: true });
      const latest = await api.getDocument(activeDoc.id).catch(() => null);
      if (latest) setActiveDoc(current => current?.id === latest.id ? latest : current);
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
      return true;
    } catch (err) {
      setErrorMessage(err instanceof Error ? err.message : t('errReviewFailed'));
      return false;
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
    format: ExportFormat,
    allowDraft = false
  ) => {
    if (documentIds.length === 0) return;
    setExporting(true);
    setErrorMessage(null);
    try {
      await api.downloadExport(documentIds, format, true, allowDraft);
      showToast(
        allowDraft
          ? locale === 'zh'
            ? '已导出草稿文件（未批准）'
            : 'Draft export downloaded (unapproved)'
          : t('toastExportDone')
      );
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
        byokConfig={byokConfig}
        wakingUp={wakingUp}
        activeNav={activeNav}
        inWorkbench={Boolean(activeDoc)}
        templateCount={templates.length}
        onSelectNav={setActiveNav}
        onBackHome={() => setActiveDoc(null)}
        onRefresh={() => void loadWorkspaceData()}
        onOpenByokModal={() => setShowByokModal(true)}
        onOpenApiModal={() => setShowApiModal(true)}
        refreshing={refreshing}
      />

      {showApiModal && (
        <ApiIntegrationModal
          templates={templates}
          onClose={() => setShowApiModal(false)}
        />
      )}

      {showByokModal && (
        <ByokModal
          current={byokConfig}
          onSave={(cfg) => {
            saveByokConfig(cfg);
            setByokConfig(cfg);
            showToast(
              cfg
                ? locale === 'zh'
                  ? `已启用临时 BYOK (${cfg.provider.toUpperCase()})，上传真实文档即生效`
                  : `Session BYOK active (${cfg.provider.toUpperCase()})`
                : locale === 'zh'
                  ? '已清除临时 BYOK 密钥'
                  : 'Session BYOK key cleared'
            );
          }}
          onClose={() => setShowByokModal(false)}
        />
      )}

      {wakingUp && (
        <div className="bg-indigo-50 border-b border-indigo-200 px-4 py-2.5 text-xs text-indigo-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Loader2 className="w-4 h-4 text-indigo-600 animate-spin shrink-0" />
            <span className="font-medium">{t('wakingBannerTitle')}</span>
          </div>
          <span className="text-[11px] text-indigo-600 font-mono">
            {t('wakingBannerAttempt', {
              attempt: wakeupAttempt,
              max: MAX_WAKEUP_RETRIES,
            })}
          </span>
        </div>
      )}

      {(errorMessage || batchNotice) && (
        <div className="bg-rose-50 border-b border-rose-200 px-4 py-2.5 text-xs text-rose-700 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{[errorMessage, batchNotice].filter(Boolean).join(' ')}</span>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={() => batchNotice ? setRetryBatch(n => n + 1) : void loadWorkspaceData()}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-rose-200 text-rose-700 hover:bg-rose-100 font-medium cursor-pointer"
            >
              <RefreshCw className="w-3 h-3" />
              {t('retryNow')}
            </button>
            <button
              type="button"
              onClick={() => { setErrorMessage(null); setBatchNotice(''); }}
              className="p-1 rounded hover:bg-rose-100 cursor-pointer"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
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
          onExportDocument={(fmt, allowDraft) =>
            handleExportDocuments([activeDoc.id], fmt, allowDraft)
          }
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
          loadingInitial={refreshing || wakingUp}
          templates={templates}
          demoCatalog={demoCatalog}
          documents={documents}
          busyMessage={busyMessage}
          asyncJob={asyncJob}
          batchQueue={batchQueue}
          exporting={exporting}
          onUploadFiles={handleUploadFiles}
          onClearBatchQueue={clearBatch}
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

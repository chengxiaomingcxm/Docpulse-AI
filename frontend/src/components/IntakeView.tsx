import { shipping } from '../lib/product';
import { useEffect, useRef, useState, type DragEvent } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  CheckCircle2,
  Clock,
  Cpu,
  Download,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Loader2,
  Play,
  Scale,
  Sparkles,
  Trash2,
  UploadCloud,
  UserCheck,
  X,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type {
  BatchUploadItem,
  DemoSampleInfo,
  DocumentJobStatus,
  DocumentListItem,
  ExportFormat,
  SelectableProvider,
  SystemStatus,
  Template,
} from '../types';

interface IntakeViewProps {
  status: SystemStatus | null;
  loadingInitial?: boolean;
  templates: Template[];
  demoCatalog: DemoSampleInfo[];
  documents: DocumentListItem[];
  busyMessage: string | null;
  asyncJob?: DocumentJobStatus | null;
  batchQueue: BatchUploadItem[];
  exporting: boolean;
  onUploadFiles: (
    files: File[],
    templateId: string,
    provider: SelectableProvider
  ) => Promise<void>;
  onClearBatchQueue: () => void;
  onLoadDemo: (sampleKey: string, provider: SelectableProvider) => Promise<void>;
  onOpenDocument: (documentId: string) => Promise<void>;
  onDeleteDocument: (documentId: string) => Promise<void>;
  onExportDocuments: (documentIds: string[], format: ExportFormat, allowDraft?: boolean) => Promise<void>;
}

const SAMPLE_ICON_MAP: Record<string, typeof FileText> = {
  invoice: FileSpreadsheet,
  contract: Scale,
  resume: UserCheck,
};

const SAMPLE_STYLE_MAP: Record<string, string> = {
  invoice: 'from-blue-500/10 to-indigo-500/5 border-blue-200/80 hover:border-blue-400',
  contract: 'from-violet-500/10 to-purple-500/5 border-violet-200/80 hover:border-violet-400',
  resume: 'from-emerald-500/10 to-teal-500/5 border-emerald-200/80 hover:border-emerald-400',
};

export function IntakeView({
  status,
  loadingInitial = false,
  templates,
  demoCatalog,
  documents,
  busyMessage,
  asyncJob = null,
  batchQueue,
  exporting,
  onUploadFiles,
  onClearBatchQueue,
  onLoadDemo,
  onOpenDocument,
  onDeleteDocument,
  onExportDocuments,
}: IntakeViewProps) {
  const { locale, t, localizeTemplateName } = useI18n();

  const [selectedTemplateId, setSelectedTemplateId] = useState<string>(shipping ? 'tpl_bill_of_lading' : 'auto');
  const [selectedProvider, setSelectedProvider] = useState<SelectableProvider>('auto');
  const [isDragging, setIsDragging] = useState(false);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const batchLedgerIds = batchQueue.flatMap(q =>
    q.status === 'done' && q.templateId === 'tpl_bill_of_lading' && q.documentId ? [q.documentId] : []);
  const selectedBills = documents.filter(d => selectedDocIds.includes(d.id) && d.template_id === 'tpl_bill_of_lading');
  const ledgerClass = 'inline-flex items-center rounded-md bg-indigo-600 px-2.5 py-1 text-xs font-semibold text-white cursor-pointer hover:bg-indigo-700 disabled:opacity-50';
  const [showQuickTour, setShowQuickTour] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('docpulse_hide_tour_v1') !== '1';
    } catch {
      return true;
    }
  });

  const dismissQuickTour = () => {
    setShowQuickTour(false);
    try {
      window.localStorage.setItem('docpulse_hide_tour_v1', '1');
    } catch {
      // ignore
    }
  };

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const cameraInputRef = useRef<HTMLInputElement | null>(null);

  // 文档列表变化时自动过滤已不存在的勾选 ID
  useEffect(() => {
    const validIds = new Set(documents.map((d) => d.id));
    setSelectedDocIds((prev) => prev.filter((id) => validIds.has(id)));
  }, [documents]);

  const effectiveTemplateId =
    selectedTemplateId === 'auto'
      ? 'auto'
      : templates.some((tpl) => tpl.id === selectedTemplateId)
        ? selectedTemplateId
        : 'auto';

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0 || busyMessage || isBatchRunning) return;
    await onUploadFiles(Array.from(fileList), effectiveTemplateId, selectedProvider);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragging(false);
    void handleFiles(e.dataTransfer.files);
  };

  const toggleSelectAll = () => {
    if (selectedDocIds.length === documents.length) {
      setSelectedDocIds([]);
    } else {
      setSelectedDocIds(documents.map((d) => d.id));
    }
  };

  const toggleSelectOne = (docId: string) => {
    setSelectedDocIds((prev) =>
      prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]
    );
  };

  const formatTime = (iso: string) => {
    try {
      return new Date(iso).toLocaleString(locale === 'en' ? 'en-US' : 'zh-CN', {
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  const getStatusBadge = (docStatus: string) => {
    switch (docStatus) {
      case 'reviewing':
        return {
          label: t('statusReviewing'),
          className: 'bg-amber-50 text-amber-700 border-amber-200',
        };
      case 'approved':
        return {
          label: t('statusApproved'),
          className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        };
      case 'rejected':
        return {
          label: t('statusRejected'),
          className: 'bg-rose-50 text-rose-700 border-rose-200',
        };
      case 'processing':
        return {
          label: t('statusProcessing'),
          className: 'bg-blue-50 text-blue-700 border-blue-200',
        };
      case 'failed':
        return {
          label: t('statusFailed'),
          className: 'bg-rose-50 text-rose-700 border-rose-200',
        };
      default:
        return {
          label: docStatus,
          className: 'bg-slate-100 text-slate-700 border-slate-200',
        };
    }
  };

  const providerLabel =
    selectedProvider === 'auto'
      ? t('providerAutoShort')
      : selectedProvider === 'openai'
        ? t('providerOpenaiShort')
        : selectedProvider === 'gemini'
          ? t('providerGeminiShort')
          : selectedProvider === 'claude'
            ? t('providerClaudeShort')
            : selectedProvider === 'custom'
              ? t('providerCustomShort')
              : t('providerDemoShort');

  const batchDoneCount = batchQueue.filter(
    (item) => item.status === 'done' || item.status === 'error'
  ).length;
  const isBatchRunning = batchQueue.some(
    (item) => item.status === 'queued' || item.status === 'uploading'
  );

  return (
    <main className="flex-1 max-w-7xl w-full mx-auto px-4 lg:px-6 py-6 space-y-6">
      {/* 15 秒 3 步交互式快速指引条（可关闭） */}
      {!shipping && showQuickTour && (
        <section className="rounded-2xl bg-gradient-to-r from-indigo-50 via-blue-50/70 to-violet-50 border border-indigo-200/80 px-4 py-3 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-700">
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-600 text-white font-semibold text-[11px] shrink-0">
              <Sparkles className="w-3 h-3" />
              {locale === 'zh' ? '15 秒体验闭环' : '15-Sec Quick Tour'}
            </span>
            <span className="font-medium">
              {locale === 'zh'
                ? '① 点击下方「财务发票样本」加载 3 行明细 → ② 修正标红税额看财务勾稽瞬间变绿 → ③ 体验 Ask AI 溯源、3-Sheet Excel 导出或顶部「配置临时 BYOK Key」上传自己的单据'
                : '① Click "Commercial SaaS Invoice" below (3 line items) → ② Fix the flagged tax amount to see Math Check turn green → ③ Try Ask AI citations, 3-Sheet Excel export, or "Set BYOK Key" in the header for your own PDFs'}
            </span>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              disabled={Boolean(busyMessage)}
              onClick={() => void onLoadDemo('invoice', selectedProvider)}
              className="px-3 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold transition cursor-pointer disabled:opacity-50"
            >
              {locale === 'zh' ? '立即体验发票闭环' : 'Launch Invoice Demo'}
            </button>
            <button
              type="button"
              onClick={dismissQuickTour}
              className="p-1 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-white/70 transition cursor-pointer"
              title={locale === 'zh' ? '关闭指引' : 'Dismiss'}
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>
        </section>
      )}

      {/* 顶部 Hero + 批量拖拽上传卡片 */}
      <section className="rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
        <div className="p-5 sm:p-6 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
            <div className="space-y-1.5">
              <div className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-white/10 text-indigo-200 border border-white/15">
                <Sparkles className="w-3.5 h-3.5" />
                {shipping ? (locale === 'zh' ? '海运单证 · 批量处理' : 'Ocean freight') : t('heroBadge')}
              </div>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight">
                {shipping ? (locale === 'zh' ? '海运提单台账' : 'Bill of lading ledger') : t('heroTitle')}
              </h1>
              <p className="text-xs sm:text-sm text-slate-300 max-w-2xl">
                {shipping ? (locale === 'zh' ? '配置视觉模型后，每票上传一个文件。核对柜数、包装、毛重与体积，再勾选提单导出 Excel。' : 'Connect a vision model, upload one file per shipment, review quantities and export Excel.') : t('heroSubtitle')}
                {window.location.hostname === 'docpulse-ai-production.up.railway.app' && (
                  <span className="block mt-2 text-amber-200">{locale === 'zh'
                    ? '公开演示仅使用脱敏文件。会话闲置一小时或服务重启后可能失效，请及时导出。海运提单可在模板中选择。'
                    : 'Use redacted files only. Export before one hour of inactivity or a restart. Select Bill of Lading for a shipment ledger.'}</span>
                )}
              </p>
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5 shrink-0">
              <label className="flex flex-col gap-1 text-xs">
                <span className="text-slate-300 font-medium">{t('extractTemplate')}</span>
                <select
                  value={effectiveTemplateId}
                  onChange={(e) => setSelectedTemplateId(e.target.value)}
                  disabled={Boolean(busyMessage) || isBatchRunning || templates.length === 0}
                  className="h-9 px-3 rounded-lg bg-white/10 border border-white/20 text-white text-xs focus:outline-none focus:ring-2 focus:ring-indigo-400 cursor-pointer disabled:opacity-70"
                >
                  <option value="auto" className="text-slate-900 font-semibold">
                    {locale === 'zh'
                      ? '✨ 自动识别单据类型并路由模板 (Auto-Classify)'
                      : '✨ Auto-Classify & Route Template'}
                  </option>
                  {templates.length === 0 ? (
                    <option value="" className="text-slate-900">
                      {loadingInitial ? t('loadingTemplates') : t('extractTemplate')}
                    </option>
                  ) : (
                    templates.map((tpl) => (
                      <option key={tpl.id} value={tpl.id} className="text-slate-900">
                        {localizeTemplateName(tpl.id, tpl.name)} (
                        {t('fieldsUnit', { count: tpl.fields_schema.length })})
                      </option>
                    ))
                  )}
                </select>
              </label>

              <label className="flex flex-col gap-1 text-xs">
                <span className="text-slate-300 font-medium flex items-center gap-1">
                  <Cpu className="w-3 h-3" />
                  {t('aiEngine')}
                </span>
                <select
                  value={selectedProvider}
                  onChange={(e) => setSelectedProvider(e.target.value as SelectableProvider)}
                  disabled={Boolean(busyMessage) || isBatchRunning}
                  className="h-9 px-3 rounded-lg bg-white/10 border border-white/20 text-white text-xs focus:outline-none focus:ring-2 focus:ring-indigo-400 cursor-pointer"
                >
                  <option value="auto" className="text-slate-900">
                    {t('providerAuto')}
                  </option>
                  <option value="openai" className="text-slate-900">
                    {t('providerOpenai')}{' '}
                    {status?.providers.openai?.configured ? '✓' : t('noKeyTag')}
                  </option>
                  <option value="gemini" className="text-slate-900">
                    {t('providerGemini')}{' '}
                    {status?.providers.gemini?.configured ? '✓' : t('noKeyTag')}
                  </option>
                  <option value="claude" className="text-slate-900">
                    {t('providerClaude')}{' '}
                    {status?.providers.claude?.configured ? '✓' : t('noKeyTag')}
                  </option>
                  <option value="custom" className="text-slate-900">
                    {t('providerCustom')}{' '}
                    {status?.providers.custom?.configured ? '✓' : t('noKeyTag')}
                  </option>
                  <option value="demo" className="text-slate-900">
                    {t('providerDemo')}
                  </option>
                </select>
              </label>
            </div>
          </div>
        </div>

        {/* 拖拽上传区域（支持多文件批量） */}
        <div className="p-5 sm:p-6 space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            className={`relative rounded-xl border-2 border-dashed p-6 sm:p-8 text-center transition ${
              isDragging
                ? 'border-indigo-500 bg-indigo-50/70'
                : 'border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-slate-50'
            }`}
          >
            {busyMessage ? (
              <div className="py-4 flex flex-col items-center justify-center gap-3 max-w-xl mx-auto">
                <Loader2 className="w-8 h-8 text-indigo-600 animate-spin" />
                <p className="text-sm font-semibold text-slate-800">{busyMessage}</p>
                {asyncJob ? (
                  <div className="w-full space-y-2.5 pt-1">
                    <div className="w-full h-2 rounded-full bg-slate-200 overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-indigo-600 to-blue-500 transition-all duration-300"
                        style={{ width: `${Math.max(10, asyncJob.progress)}%` }}
                      />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                      {(
                        [
                          ['rendering', locale === 'zh' ? '1. 高清渲染' : '1. Render Pages'],
                          ['classifying', locale === 'zh' ? '2. 自动分类' : '2. Auto-Classify'],
                          ['extracting', locale === 'zh' ? '3. 结构化提取' : '3. AI Extract'],
                          ['validating', locale === 'zh' ? '4. 坐标与勾稽' : '4. BBox & Check'],
                        ] as const
                      ).map(([stageKey, label], idx) => {
                        const order = ['rendering', 'classifying', 'extracting', 'validating', 'completed'];
                        const curIdx = order.indexOf(asyncJob.stage);
                        const done = curIdx > idx;
                        const active = curIdx === idx;
                        return (
                          <div
                            key={stageKey}
                            className={`rounded-lg px-2 py-1.5 border font-medium flex items-center justify-center gap-1 ${
                              done
                                ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                                : active
                                  ? 'bg-indigo-50 border-indigo-300 text-indigo-700 animate-pulse'
                                  : 'bg-white border-slate-200 text-slate-400'
                            }`}
                          >
                            {done && <CheckCircle2 className="w-3 h-3 shrink-0" />}
                            <span className="truncate">{label}</span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-slate-500">{t('processingHint')}</p>
                )}
              </div>
            ) : (
              <div className="flex flex-col items-center gap-3">
                <div className="w-12 h-12 rounded-2xl bg-indigo-50 border border-indigo-100 text-indigo-600 flex items-center justify-center">
                  <UploadCloud className="w-6 h-6" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-semibold text-slate-800">{t('dropTitle')}</p>
                  <p className="text-xs text-slate-500">{shipping ? (locale === 'zh' ? '支持多页 PDF 和扫描图片，可一次选择多票提单' : 'Drop multiple PDFs or scans, one file per shipment') : t('dropMultiHint')}</p>
                </div>

                <div className="flex flex-wrap items-center justify-center gap-2.5 pt-1">
                  <button
                    type="button"
                    disabled={isBatchRunning}
                    onClick={() => fileInputRef.current?.click()}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer disabled:opacity-50"
                  >
                    <UploadCloud className="w-4 h-4" />
                    {t('chooseLocalFile')}
                  </button>

                  <button
                    type="button"
                    disabled={isBatchRunning}
                    onClick={() => cameraInputRef.current?.click()}
                    className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                  >
                    <Camera className="w-4 h-4 text-indigo-600" />
                    {t('cameraCapture')}
                  </button>
                </div>

                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/*"
                  className="hidden"
                  onChange={(e) => {
                    void handleFiles(e.target.files);
                    e.target.value = '';
                  }}
                />
                <input
                  ref={cameraInputRef}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="hidden"
                  onChange={(e) => {
                    void handleFiles(e.target.files);
                    e.target.value = '';
                  }}
                />
              </div>
            )}
          </div>

          {/* 多文件批量处理进度队列 */}
          {batchQueue.length > 0 && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-3.5 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-indigo-900">
                  {t('batchQueueTitle', {
                    done: batchDoneCount,
                    total: batchQueue.length,
                  })}
                </span>
                {!isBatchRunning && batchLedgerIds.length > 0 && (
                  <button type="button" disabled={exporting} className={ledgerClass}
                    onClick={() => void onExportDocuments(batchLedgerIds, 'ledger', true)}>
                    {locale === 'zh' ? '导出成功项提单台账（允许草稿）' : 'B/L ledger · successful uploads (drafts allowed)'}
                  </button>
                )}
                {!isBatchRunning && (
                  <button
                    type="button"
                    onClick={onClearBatchQueue}
                    className="text-[11px] font-medium text-slate-500 hover:text-slate-800 cursor-pointer"
                  >
                    {t('batchClearDone')}
                  </button>
                )}
              </div>

              {batchQueue.every(q => q.documentId) && (
                <p className="text-xs text-emerald-800">{locale === 'zh' ? '整批已接收，可刷新查看进度' : 'Batch received. Safe to refresh.'}</p>
              )}
              {batchQueue.some(q => !q.documentId && q.status === 'uploading') && (
                <p className="text-xs text-amber-800">{locale === 'zh' ? '文件传输中，请勿刷新。服务器接收后可刷新查看后台进度。' : 'Keep this tab open until uploads finish.'}</p>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
                {batchQueue.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-lg bg-white border border-slate-200 px-3 py-2 flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex items-center gap-2 min-w-0">
                      {item.status === 'uploading' && (
                        <Loader2 className="w-3.5 h-3.5 text-indigo-600 animate-spin shrink-0" />
                      )}
                      {item.status === 'queued' && (
                        <Clock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      )}
                      {item.status === 'done' && (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                      )}
                      {item.status === 'error' && (
                        <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                      )}
                      <div className="min-w-0">
                        <div className="font-medium text-slate-800 truncate">
                          {item.filename}
                        </div>
                        {item.documentId && (
                          <div className="text-[11px] text-slate-600" title={item.documentId}>
                            #{item.documentId.slice(-8)} · {locale === 'zh' ? '执行' : 'Runs'} {item.starts} · Gemini HTTP {item.geminiRequests}
                          </div>
                        )}
                        <div className="text-[10px] text-slate-500 truncate">
                          {item.status === 'unknown' && (locale === 'zh' ? '进度未知，刷新重查' : 'Refresh to check progress')}
                          {item.status === 'queued' && t('batchStatusQueued')}
                          {item.status === 'uploading' && (item.documentId ? (locale === 'zh' ? '后台处理 ' : 'Processing ') + (item.progress ?? 0) + '%' : t('batchStatusUploading'))}
                          {item.status === 'done' &&
                            (item.autoClassified && item.routedTemplateName
                              ? locale === 'zh'
                                ? `✨ 自动路由 → ${item.routedTemplateName}`
                                : `✨ Routed → ${item.routedTemplateName}`
                              : t('batchStatusDone'))}
                          {item.status === 'error' && (item.error || t('batchStatusError'))}
                        </div>
                      </div>
                    </div>

                    {item.status === 'done' && item.documentId && (
                      <button
                        type="button"
                        onClick={() => void onOpenDocument(item.documentId!)}
                        className="px-2 py-1 rounded bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-[11px] font-semibold shrink-0 cursor-pointer"
                      >
                        {t('batchOpenItem')}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </section>

      {!shipping && (
      <section className="space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Play className="w-4 h-4 text-indigo-600" />
            {t('demoSectionTitle')}
          </h2>
          <p className="text-xs text-slate-500 mt-0.5">
            {t('demoSectionSubtitle', { provider: providerLabel })}
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {demoCatalog.length === 0 && loadingInitial
            ? [0, 1, 2].map((idx) => (
                <div
                  key={`skeleton-${idx}`}
                  className="rounded-2xl p-4 bg-white border border-slate-200 shadow-2xs flex flex-col justify-between gap-3 animate-pulse"
                >
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="w-9 h-9 rounded-xl bg-slate-200/80" />
                      <div className="h-5 w-20 rounded-full bg-slate-200/80" />
                    </div>
                    <div className="h-4 w-3/4 rounded bg-slate-200/90" />
                    <div className="space-y-1.5">
                      <div className="h-3 w-full rounded bg-slate-100" />
                      <div className="h-3 w-5/6 rounded bg-slate-100" />
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-2">
                    <div className="h-3.5 w-28 rounded bg-indigo-100" />
                    <div className="h-4 w-4 rounded bg-indigo-100" />
                  </div>
                </div>
              ))
            : demoCatalog.map((item) => {
            const Icon = SAMPLE_ICON_MAP[item.key] ?? FileText;
            const style =
              SAMPLE_STYLE_MAP[item.key] ??
              'from-slate-50 to-white border-slate-200 hover:border-slate-400';
            const hasAnyConfiguredProvider = Boolean(
              status?.providers.openai?.configured ||
                status?.providers.gemini?.configured ||
                status?.providers.claude?.configured ||
                status?.providers.custom?.configured
            );
            const effectiveDemoProvider: SelectableProvider =
              selectedProvider === 'auto' && !hasAnyConfiguredProvider
                ? 'demo'
                : selectedProvider;

            return (
              <button
                key={item.key}
                type="button"
                disabled={Boolean(busyMessage) || isBatchRunning}
                onClick={() => void onLoadDemo(item.key, effectiveDemoProvider)}
                className={`group text-left rounded-2xl p-4 bg-gradient-to-br border transition shadow-2xs cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed flex flex-col justify-between gap-3 ${style}`}
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="w-9 h-9 rounded-xl bg-white shadow-xs border border-slate-200/80 flex items-center justify-center text-slate-700">
                      <Icon className="w-4 h-4" />
                    </div>
                    <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-white/90 text-slate-700 border border-slate-200">
                      {item.badge}
                    </span>
                  </div>
                  <div className="font-semibold text-sm text-slate-900">{item.title}</div>
                  <p className="text-xs text-slate-600 leading-relaxed">{item.subtitle}</p>
                </div>

                <div className="flex items-center justify-between text-xs font-semibold text-indigo-700 pt-1">
                  <span>{t('demoCardAction')}</span>
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
                </div>
              </button>
            );
          })}
        </div>
      </section>

      )}
      {/* 最近处理的文档任务队列（支持批量勾选导出） */}
      <section className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Clock className="w-4 h-4 text-slate-500" />
            {t('recentTasksTitle', { count: documents.length })}
          </h2>

          {/* 批量勾选导出工具栏 */}
          {selectedDocIds.length > 0 && (
            <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 rounded-xl bg-indigo-50 border border-indigo-200 text-xs">
              <span className="font-semibold text-indigo-800">
                {t('selectedCountLabel', { count: selectedDocIds.length })}
              </span>
              <div className="h-3.5 w-px bg-indigo-200" />
              <button
                type="button"
                disabled={exporting}
                onClick={() => void onExportDocuments(selectedDocIds, 'xlsx')}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-semibold transition cursor-pointer disabled:opacity-50"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                {t('exportExcel')}
              </button>
              {selectedBills.length === selectedDocIds.length && (
                <button type="button" disabled={exporting} className={ledgerClass}
                  onClick={() => void onExportDocuments(selectedDocIds, 'ledger', selectedBills.some(d => d.status !== 'approved'))}>
                  {selectedBills.some(d => d.status !== 'approved')
                    ? (locale === 'zh' ? '导出草稿台账' : 'Draft B/L ledger')
                    : (locale === 'zh' ? '导出已批准提单台账' : 'Approved B/L ledger')}
                </button>
              )}
              <button
                type="button"
                disabled={exporting}
                onClick={() => void onExportDocuments(selectedDocIds, 'csv')}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 font-medium transition cursor-pointer disabled:opacity-50"
              >
                <Download className="w-3.5 h-3.5" />
                {t('exportCsv')}
              </button>
              <button
                type="button"
                disabled={exporting}
                onClick={() => void onExportDocuments(selectedDocIds, 'json')}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 font-medium transition cursor-pointer disabled:opacity-50"
              >
                <FileCode2 className="w-3.5 h-3.5" />
                {t('exportJson')}
              </button>
            </div>
          )}
        </div>

        {documents.length === 0 ? (
          <div className="rounded-2xl bg-white border border-slate-200 p-8 text-center text-xs text-slate-500">
            {t('recentTasksEmpty')}
          </div>
        ) : (
          <div className="rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-medium">
                    <th className="py-3 pl-4 pr-2 w-9">
                      <input
                        type="checkbox"
                        checked={
                          documents.length > 0 &&
                          selectedDocIds.length === documents.length
                        }
                        onChange={toggleSelectAll}
                        className="rounded border-slate-300 text-indigo-600 cursor-pointer"
                      />
                    </th>
                    <th className="py-3 px-3">{t('colDocName')}</th>
                    <th className="py-3 px-3">{t('colTemplate')}</th>
                    <th className="py-3 px-3">{t('colEngineLatency')}</th>
                    <th className="py-3 px-3">{t('colReviewHint')}</th>
                    <th className="py-3 px-3">{t('colStatus')}</th>
                    <th className="py-3 px-3">{t('colTime')}</th>
                    <th className="py-3 px-4 text-right">{t('colAction')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {documents.map((doc) => {
                    const badge = getStatusBadge(doc.status);
                    const checked = selectedDocIds.includes(doc.id);
                    return (
                      <tr
                        key={doc.id}
                        className={`transition cursor-pointer ${
                          checked ? 'bg-indigo-50/40' : 'hover:bg-slate-50/80'
                        }`}
                        onClick={() => void onOpenDocument(doc.id)}
                      >
                        <td
                          className="py-3 pl-4 pr-2"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleSelectOne(doc.id)}
                            className="rounded border-slate-300 text-indigo-600 cursor-pointer"
                          />
                        </td>
                        <td className="py-3 px-3 font-medium text-slate-900">
                          <div className="flex items-center gap-2">
                            <FileText className="w-4 h-4 text-indigo-500 shrink-0" />
                            <span className="truncate max-w-56">{doc.filename}</span>
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 shrink-0">
                              {t('pagesUnit', { count: doc.page_count })}
                            </span>
                          </div>
                        </td>
                        <td className="py-3 px-3 text-slate-600">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span>{localizeTemplateName(doc.template_id, doc.template_name)}</span>
                            {doc.auto_classified && (
                              <span
                                title={doc.classification_reason ?? ''}
                                className="inline-flex items-center gap-0.5 text-[10px] font-semibold px-1.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200"
                              >
                                <Sparkles className="w-2.5 h-2.5" />
                                {locale === 'zh' ? '自动路由' : 'Auto'}
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="py-3 px-3 text-slate-500 font-mono text-[11px]">
                          {doc.provider} · {doc.processing_ms}ms
                        </td>
                        <td className="py-3 px-3">
                          {doc.status === 'failed' ? (
                            <span className="text-red-600">{locale === 'zh' ? '点击查看失败原因' : 'View error'}</span>
                          ) : !doc.has_results || ['pending', 'processing'].includes(doc.status) ? (
                            <span>{locale === 'zh' ? '暂无可用结果' : 'No results yet'}</span>
                          ) : doc.low_confidence_count > 0 ? (
                            <span className="inline-flex items-center gap-1 text-amber-700 bg-amber-50 border border-amber-200 px-2 py-0.5 rounded-full text-[11px]">
                              <AlertTriangle className="w-3 h-3" />
                              {t('lowConfHint', { count: doc.low_confidence_count })}
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-emerald-700 text-[11px]">
                              <CheckCircle2 className="w-3.5 h-3.5" />
                              {t('allHighConf')}
                            </span>
                          )}
                        </td>
                        <td className="py-3 px-3">
                          <span
                            className={`inline-flex px-2 py-0.5 rounded-full border text-[11px] font-medium ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-slate-400 tabular-nums">
                          {formatTime(doc.created_at)}
                        </td>
                        <td
                          className="py-3 px-4 text-right"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void onOpenDocument(doc.id)}
                              className="px-2.5 py-1 rounded-md bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-medium transition cursor-pointer"
                            >
                              {t('openWorkbench')}
                            </button>
                            <button
                              type="button"
                              onClick={() => void onDeleteDocument(doc.id)}
                              className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                              title={t('deleteDoc')}
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}

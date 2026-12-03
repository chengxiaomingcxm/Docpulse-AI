import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  Cpu,
  Crosshair,
  Download,
  FileCode2,
  FileDiff,
  FileSpreadsheet,
  FileText,
  Filter,
  GitCompareArrows,
  Loader2,
  Lock,
  MapPin,
  MessageSquareText,
  Plus,
  RefreshCw,
  RotateCcw,
  Save,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  Sparkles,
  Table2,
  Trash2,
  Unlock,
  Webhook,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { evaluateValidationRules } from '../lib/validator';
import type {
  DocumentDetail,
  ExportFormat,
  ExtractedFieldItem,
  QACitationItem,
  ReviewAction,
  ReviewFieldPatch,
  SelectableProvider,
  SystemStatus,
  TableColumnDef,
} from '../types';
import { DocumentAskPanel } from './DocumentAskPanel';
import { DocumentCanvas } from './DocumentCanvas';
import { WebhookModal } from './WebhookModal';

interface WorkbenchViewProps {
  document: DocumentDetail;
  status: SystemStatus | null;
  reExtracting: boolean;
  savingReview: boolean;
  exporting: boolean;
  onReExtract: (provider: SelectableProvider) => Promise<void>;
  onSubmitReview: (payload: {
    fields: ReviewFieldPatch[];
    action: ReviewAction;
    reviewer_note: string;
  }) => Promise<void>;
  onResetReview: () => Promise<void>;
  onExportDocument: (format: ExportFormat) => Promise<void>;
  onWebhookDelivered: () => void;
}

const LOW_CONF_THRESHOLD = 0.8;

function toStr(val: unknown): string {
  if (val === null || val === undefined) return '';
  if (Array.isArray(val)) return `${val.length} line item(s)`;
  return String(val);
}

function normalizeComparable(val: unknown): string {
  if (Array.isArray(val)) {
    const cleaned = val.map((row) => {
      if (row && typeof row === 'object') {
        const out: Record<string, string> = {};
        for (const k of Object.keys(row as Record<string, unknown>).sort()) {
          if (!k.startsWith('_')) {
            out[k] = String((row as Record<string, unknown>)[k] ?? '').trim();
          }
        }
        return out;
      }
      return String(row ?? '').trim();
    });
    return JSON.stringify(cleaned);
  }
  if (val === null || val === undefined) return '';
  return String(val).trim();
}

export function WorkbenchView({
  document,
  status,
  reExtracting,
  savingReview,
  exporting,
  onReExtract,
  onSubmitReview,
  onResetReview,
  onExportDocument,
  onWebhookDelivered,
}: WorkbenchViewProps) {
  const { locale, t, localizeTemplateName, localizeFieldLabel, localizeFieldDesc } =
    useI18n();

  const aiFieldsMap = useMemo(() => {
    const map: Record<string, ExtractedFieldItem> = {};
    for (const item of document.extraction?.ai_fields ?? []) {
      map[item.key] = item;
    }
    return map;
  }, [document.extraction?.ai_fields]);

  const serverFields = useMemo(
    () =>
      document.extraction?.reviewed_fields ??
      document.extraction?.ai_fields ??
      [],
    [document.extraction]
  );

  const [fields, setFields] = useState<ExtractedFieldItem[]>(serverFields);
  const [reviewerNote, setReviewerNote] = useState<string>(
    document.extraction?.reviewer_note ?? ''
  );
  const [activeFieldKey, setActiveFieldKey] = useState<string | null>(
    serverFields[0]?.key ?? null
  );
  const [selectionNonce, setSelectionNonce] = useState(0);
  const [activeCitation, setActiveCitation] = useState<QACitationItem | null>(null);
  const [citationNonce, setCitationNonce] = useState(0);
  const [onlyLowConf, setOnlyLowConf] = useState(false);
  const [rightTab, setRightTab] = useState<'fields' | 'diff' | 'ask'>('fields');
  const [mobileTab, setMobileTab] = useState<'canvas' | 'form'>('canvas');
  const [targetProvider, setTargetProvider] = useState<SelectableProvider>(
    (document.provider as SelectableProvider) || 'auto'
  );
  const [dirty, setDirty] = useState(false);
  const [showExportMenu, setShowExportMenu] = useState(false);
  const [showWebhookModal, setShowWebhookModal] = useState(false);

  const fieldRowRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const inputRefs = useRef<Record<string, HTMLInputElement | HTMLTextAreaElement | null>>({});

  const isLocked = document.status === 'approved';

  // 文档切换或服务端提交返回后同步本地状态
  useEffect(() => {
    setFields(serverFields);
    setReviewerNote(document.extraction?.reviewer_note ?? '');
    setDirty(false);
    setTargetProvider((document.provider as SelectableProvider) || 'auto');
  }, [document.id, document.updated_at, document.provider, document.extraction?.reviewer_note, serverFields]);

  // 初次打开文档时自动聚焦到首个未复核低置信度字段
  useEffect(() => {
    const firstFlagged = serverFields.find(
      (f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed
    );
    const fallback = serverFields[0];
    setActiveFieldKey(firstFlagged?.key ?? fallback?.key ?? null);
    setSelectionNonce((n) => n + 1);
    setActiveCitation(null);
  }, [document.id]);

  // 实时计算字段 modified 标记（始终以不可变 ai_fields 为基准，兼容 table 字段）
  const liveFields = useMemo(() => {
    return fields.map((f) => {
      const aiNorm = normalizeComparable(aiFieldsMap[f.key]?.value);
      const curNorm = normalizeComparable(f.value);
      return {
        ...f,
        modified: curNorm !== aiNorm,
      };
    });
  }, [fields, aiFieldsMap]);

  // 实时运行确定性业务规则与财务勾稽校验（修改金额/明细行瞬间响应）
  const liveValidations = useMemo(
    () => evaluateValidationRules(document.template?.validation_rules, liveFields),
    [document.template?.validation_rules, liveFields]
  );

  const failedValidations = useMemo(
    () => liveValidations.filter((v) => !v.passed),
    [liveValidations]
  );

  const validationErrorKeys = useMemo(() => {
    const set = new Set<string>();
    for (const v of failedValidations) {
      for (const k of v.involved_keys) set.add(k);
    }
    return set;
  }, [failedValidations]);

  const liveDiffs = useMemo(() => {
    return liveFields
      .filter((f) => f.modified)
      .map((f) => ({
        key: f.key,
        label: localizeFieldLabel(f.key, f.label),
        page: f.page,
        oldValue: toStr(aiFieldsMap[f.key]?.value),
        newValue: toStr(f.value),
        confidence: f.confidence,
      }));
  }, [liveFields, aiFieldsMap, localizeFieldLabel]);

  const totalCount = liveFields.length;
  const editedCount = liveDiffs.length;
  const reviewedCount = useMemo(
    () => liveFields.filter((f) => f.reviewed).length,
    [liveFields]
  );
  const liveAccuracyPct = useMemo(() => {
    if (totalCount === 0) return 100;
    return Math.round(((totalCount - editedCount) / totalCount) * 1000) / 10;
  }, [totalCount, editedCount]);

  const lowConfCount = useMemo(
    () => liveFields.filter((f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed).length,
    [liveFields]
  );

  const groundedCount = useMemo(
    () => liveFields.filter((f) => f.bbox !== null).length,
    [liveFields]
  );

  const handleSelectField = useCallback(
    (fieldKey: string, source: 'canvas' | 'form', shouldFocusInput = false) => {
      setActiveCitation(null);
      setActiveFieldKey(fieldKey);
      if (source === 'form') {
        setSelectionNonce((n) => n + 1);
      } else {
        setRightTab('fields');
        const clicked = liveFields.find((f) => f.key === fieldKey);
        if (onlyLowConf && clicked && clicked.confidence >= LOW_CONF_THRESHOLD) {
          setOnlyLowConf(false);
        }
        window.setTimeout(() => {
          const row = fieldRowRefs.current[fieldKey];
          if (row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const inputEl = inputRefs.current[fieldKey];
          if (inputEl) inputEl.focus({ preventScroll: true });
        }, 40);
      }

      if (shouldFocusInput) {
        window.setTimeout(() => {
          const row = fieldRowRefs.current[fieldKey];
          if (row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const inputEl = inputRefs.current[fieldKey];
          if (inputEl) {
            inputEl.focus({ preventScroll: true });
            if ('select' in inputEl) inputEl.select();
          }
        }, 40);
      }
    },
    [liveFields, onlyLowConf]
  );

  const handleFocusCitation = useCallback((citation: QACitationItem) => {
    setActiveCitation(citation);
    setCitationNonce((n) => n + 1);
  }, []);

  const handleAppendReviewerNote = useCallback(
    (noteSnippet: string) => {
      if (isLocked) return;
      setReviewerNote((prev) => (prev.trim() ? `${prev.trim()}\n${noteSnippet}` : noteSnippet));
      setDirty(true);
    },
    [isLocked]
  );

  const handleFieldValueChange = (fieldKey: string, nextValue: string) => {
    if (isLocked) return;
    setDirty(true);
    setFields((prev) =>
      prev.map((item) => {
        if (item.key !== fieldKey) return item;
        const isMod =
          normalizeComparable(nextValue) !== normalizeComparable(aiFieldsMap[fieldKey]?.value);
        return {
          ...item,
          value: nextValue,
          modified: isMod,
          reviewed: isMod ? true : item.reviewed,
        };
      })
    );
  };

  const handleTableRowsChange = (
    fieldKey: string,
    nextRows: Record<string, unknown>[]
  ) => {
    if (isLocked) return;
    setDirty(true);
    setFields((prev) =>
      prev.map((item) => {
        if (item.key !== fieldKey) return item;
        const isMod =
          normalizeComparable(nextRows) !== normalizeComparable(aiFieldsMap[fieldKey]?.value);
        return {
          ...item,
          value: nextRows,
          modified: isMod,
          reviewed: isMod ? true : item.reviewed,
        };
      })
    );
  };

  const handleToggleReviewed = (fieldKey: string) => {
    if (isLocked) return;
    setDirty(true);
    setFields((prev) =>
      prev.map((item) =>
        item.key === fieldKey ? { ...item, reviewed: !item.reviewed } : item
      )
    );
  };

  const handleRevertSingleField = (fieldKey: string) => {
    if (isLocked) return;
    const aiItem = aiFieldsMap[fieldKey];
    if (!aiItem) return;
    setDirty(true);
    setFields((prev) =>
      prev.map((item) =>
        item.key === fieldKey
          ? { ...item, value: aiItem.value, modified: false }
          : item
      )
    );
  };

  // 跳转到下一个待复核字段（优先低置信度未确认，其次任意未确认，最后循环）
  const jumpToNextFlagged = useCallback(() => {
    if (liveFields.length === 0) return;
    setRightTab('fields');
    const curIdx = liveFields.findIndex((f) => f.key === activeFieldKey);
    const rotated = [
      ...liveFields.slice(curIdx + 1),
      ...liveFields.slice(0, curIdx + 1),
    ];
    const nextTarget =
      rotated.find((f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed) ??
      rotated.find((f) => !f.reviewed) ??
      rotated[0];

    if (nextTarget) {
      if (onlyLowConf && nextTarget.confidence >= LOW_CONF_THRESHOLD) {
        setOnlyLowConf(false);
      }
      handleSelectField(nextTarget.key, 'form', true);
    }
  }, [liveFields, activeFieldKey, onlyLowConf, handleSelectField]);

  const triggerSubmit = useCallback(
    async (action: ReviewAction) => {
      const patches: ReviewFieldPatch[] = liveFields.map((f) => ({
        key: f.key,
        value: f.value,
        reviewed: f.reviewed,
      }));
      await onSubmitReview({
        fields: patches,
        action,
        reviewer_note: reviewerNote,
      });
    },
    [liveFields, reviewerNote, onSubmitReview]
  );

  // 全局快捷键：Alt+↓ 跳下一待复核；Ctrl+S 保存草稿
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && (e.key === 'ArrowDown' || e.key.toLowerCase() === 'n')) {
        e.preventDefault();
        jumpToNextFlagged();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (!isLocked && !savingReview) {
          void triggerSubmit('save_draft');
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [jumpToNextFlagged, isLocked, savingReview, triggerSubmit]);

  const displayedFields = useMemo(() => {
    if (!onlyLowConf) return liveFields;
    return liveFields.filter((f) => f.confidence < LOW_CONF_THRESHOLD);
  }, [liveFields, onlyLowConf]);

  const schemaMap = useMemo(() => {
    const map: Record<
      string,
      { required?: boolean; description?: string; columns?: TableColumnDef[] }
    > = {};
    for (const item of document.template?.fields_schema ?? []) {
      map[item.key] = {
        required: item.required,
        description: item.description,
        columns: item.columns,
      };
    }
    return map;
  }, [document.template]);

  const templateDisplayName = localizeTemplateName(
    document.template_id,
    document.template?.name ?? document.template_id
  );

  const reviewedTimeStr = useMemo(() => {
    if (!document.reviewed_at) return '';
    try {
      return new Date(document.reviewed_at).toLocaleString(
        locale === 'en' ? 'en-US' : 'zh-CN',
        { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' }
      );
    } catch {
      return document.reviewed_at;
    }
  }, [document.reviewed_at, locale]);

  return (
    <div className="flex-1 flex flex-col min-h-0 h-[calc(100vh-3.5rem)]">
      {/* 顶部文档元信息与引擎操作条 */}
      <div className="bg-white border-b border-slate-200 px-3 lg:px-5 py-2.5 flex flex-wrap items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
            <FileText className="w-4 h-4" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-900 truncate max-w-52 sm:max-w-96">
                {document.filename}
              </h2>
              <span className="hidden sm:inline-flex text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 border border-slate-200 shrink-0">
                {templateDisplayName}
              </span>
              {document.auto_classified && (
                <span
                  title={document.classification_reason ?? ''}
                  className="hidden md:inline-flex items-center gap-1 text-[10px] font-semibold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 shrink-0"
                >
                  <Sparkles className="w-2.5 h-2.5" />
                  {locale === 'zh'
                    ? `自动路由 ${Math.round((document.classification_confidence ?? 0.9) * 100)}%`
                    : `Auto-Routed ${Math.round((document.classification_confidence ?? 0.9) * 100)}%`}
                </span>
              )}
            </div>
            <div className="flex items-center gap-3 text-[11px] text-slate-500 mt-0.5">
              <span>
                {t('metaEngine', {
                  provider: document.provider,
                  model: document.model_name,
                })}
              </span>
              <span>{t('metaLatency', { ms: document.processing_ms })}</span>
              <span className="hidden md:inline">
                {t('metaGrounded', { located: groundedCount, total: totalCount })}
              </span>
              {(document.prompt_tokens > 0 || document.completion_tokens > 0) && (
                <span className="hidden lg:inline">
                  Tokens: {document.prompt_tokens + document.completion_tokens}
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* 单份文档导出下拉菜单 */}
          <div className="relative">
            <button
              type="button"
              disabled={exporting}
              onClick={() => setShowExportMenu((v) => !v)}
              className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-medium transition cursor-pointer disabled:opacity-50"
            >
              {exporting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download className="w-3.5 h-3.5 text-emerald-600" />
              )}
              <span>{t('exportBtn')}</span>
              <ChevronDown className="w-3 h-3 text-slate-400" />
            </button>
            {showExportMenu && (
              <>
                <div
                  className="fixed inset-0 z-20"
                  onClick={() => setShowExportMenu(false)}
                />
                <div className="absolute right-0 mt-1.5 w-44 rounded-xl bg-white border border-slate-200 shadow-lg py-1 z-30 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void onExportDocument('xlsx');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-600" />
                    {t('exportExcel')}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void onExportDocument('csv');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5 text-blue-600" />
                    {t('exportCsv')}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void onExportDocument('json');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <FileCode2 className="w-3.5 h-3.5 text-violet-600" />
                    {t('exportJson')}
                  </button>
                </div>
              </>
            )}
          </div>

          {/* Webhook 企业集成推送按钮 */}
          <button
            type="button"
            onClick={() => setShowWebhookModal(true)}
            className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold transition cursor-pointer"
          >
            <Webhook className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">{t('webhookBtn')}</span>
          </button>

          <div className="h-4 w-px bg-slate-200 hidden sm:block" />

          <div className="flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-slate-400 hidden sm:block" />
            <select
              value={targetProvider}
              onChange={(e) => setTargetProvider(e.target.value as SelectableProvider)}
              disabled={reExtracting || savingReview}
              className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-slate-50 text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 cursor-pointer"
            >
              <option value="demo">{t('providerDemoShort')}</option>
              <option value="openai">
                {t('providerOpenaiShort')}{' '}
                {status?.providers.openai?.configured ? '✓' : t('noKeyTag')}
              </option>
              <option value="gemini">
                {t('providerGeminiShort')}{' '}
                {status?.providers.gemini?.configured ? '✓' : t('noKeyTag')}
              </option>
              <option value="claude">
                {t('providerClaudeShort')}{' '}
                {status?.providers.claude?.configured ? '✓' : t('noKeyTag')}
              </option>
              <option value="custom">
                {t('providerCustomShort')}{' '}
                {status?.providers.custom?.configured ? '✓' : t('noKeyTag')}
              </option>
              <option value="auto">{t('providerAutoShort')}</option>
            </select>
            <button
              type="button"
              disabled={reExtracting || savingReview}
              onClick={() => void onReExtract(targetProvider)}
              className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium transition cursor-pointer disabled:opacity-50"
            >
              {reExtracting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <RefreshCw className="w-3.5 h-3.5" />
              )}
              {t('reExtract')}
            </button>
          </div>
        </div>
      </div>

      {/* 审核已锁定 / 已驳回 状态横幅 */}
      {document.status === 'approved' && (
        <div className="bg-emerald-50 border-b border-emerald-200 px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-emerald-800 shrink-0">
          <div className="flex items-center gap-2 font-medium">
            <Lock className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
            <span>
              {t('bannerApproved', {
                time: reviewedTimeStr,
                acc: liveAccuracyPct,
                edited: editedCount,
              })}
            </span>
          </div>
          <button
            type="button"
            disabled={savingReview}
            onClick={() => void triggerSubmit('reopen')}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-emerald-300 text-emerald-800 hover:bg-emerald-100/70 font-semibold transition cursor-pointer"
          >
            <Unlock className="w-3.5 h-3.5" />
            {t('reopenDoc')}
          </button>
        </div>
      )}

      {document.status === 'rejected' && (
        <div className="bg-rose-50 border-b border-rose-200 px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-800 shrink-0">
          <div className="flex items-center gap-2 font-medium">
            <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
            <span>{t('bannerRejected')}</span>
          </div>
          <button
            type="button"
            disabled={savingReview}
            onClick={() => void triggerSubmit('reopen')}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-rose-300 text-rose-800 hover:bg-rose-100/70 font-semibold transition cursor-pointer"
          >
            <Unlock className="w-3.5 h-3.5" />
            {t('reopenDoc')}
          </button>
        </div>
      )}

      {/* 移动端分屏切换 Tab */}
      <div className="lg:hidden grid grid-cols-2 bg-white border-b border-slate-200 p-1.5 gap-1.5 shrink-0">
        <button
          type="button"
          onClick={() => setMobileTab('canvas')}
          className={`py-1.5 rounded-lg text-xs font-semibold transition ${
            mobileTab === 'canvas'
              ? 'bg-indigo-600 text-white shadow-xs'
              : 'bg-slate-100 text-slate-600'
          }`}
        >
          {t('tabCanvas', { count: document.page_count })}
        </button>
        <button
          type="button"
          onClick={() => setMobileTab('form')}
          className={`py-1.5 rounded-lg text-xs font-semibold transition ${
            mobileTab === 'form'
              ? 'bg-indigo-600 text-white shadow-xs'
              : 'bg-slate-100 text-slate-600'
          }`}
        >
          {t('tabForm', { count: totalCount })}
        </button>
      </div>

      {/* 核心左右分屏区 */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* 左侧：高清文档画布 */}
        <div
          className={`w-full lg:w-[56%] h-full min-h-0 ${
            mobileTab === 'canvas' ? 'block' : 'hidden lg:block'
          }`}
        >
          <DocumentCanvas
            pages={document.pages_meta}
            fields={liveFields}
            activeFieldKey={activeFieldKey}
            selectionNonce={selectionNonce}
            activeCitation={activeCitation}
            citationNonce={citationNonce}
            onSelectField={(key, src) => handleSelectField(key, src)}
          />
        </div>

        {/* 右侧：结构化校对 + Diff 审计面板 */}
        <div
          className={`w-full lg:w-[44%] h-full min-h-0 flex flex-col bg-slate-50 ${
            mobileTab === 'form' ? 'flex' : 'hidden lg:flex'
          }`}
        >
          {/* 顶部 Tab 切换与效率按钮 */}
          <div className="px-3.5 py-2 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium">
              <button
                type="button"
                onClick={() => setRightTab('fields')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  rightTab === 'fields'
                    ? 'bg-white text-indigo-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5" />
                {t('tabFieldsReview', { count: totalCount })}
              </button>
              <button
                type="button"
                onClick={() => setRightTab('diff')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  rightTab === 'diff'
                    ? 'bg-white text-violet-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <GitCompareArrows className="w-3.5 h-3.5" />
                {t('tabDiffAudit', { count: editedCount })}
              </button>
              <button
                type="button"
                onClick={() => setRightTab('ask')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  rightTab === 'ask'
                    ? 'bg-white text-cyan-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <MessageSquareText className="w-3.5 h-3.5" />
                {t('tabAskAi')}
              </button>
            </div>

            <div className="flex items-center gap-1.5">
              {rightTab === 'fields' && (
                <>
                  <button
                    type="button"
                    onClick={jumpToNextFlagged}
                    title={t('nextFlaggedTooltip')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100 transition cursor-pointer"
                  >
                    <SkipForward className="w-3 h-3" />
                    {t('nextFlaggedBtn')}
                  </button>

                  <button
                    type="button"
                    onClick={() => setOnlyLowConf((v) => !v)}
                    className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border transition cursor-pointer ${
                      onlyLowConf
                        ? 'bg-amber-50 text-amber-800 border-amber-300'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <Filter className="w-3 h-3" />
                    <span className="hidden sm:inline">
                      {onlyLowConf ? t('showAllFields') : t('onlyLowConfFields')}
                    </span>
                    {lowConfCount > 0 && !onlyLowConf && (
                      <span className="px-1 rounded bg-amber-100 text-amber-800 text-[10px]">
                        {lowConfCount}
                      </span>
                    )}
                  </button>
                </>
              )}
            </div>
          </div>

          {/* 内容滚动区：Tab 1 字段校对 / Tab 2 Diff 审计 / Tab 3 Ask AI 视觉溯源问答 */}
          {rightTab === 'ask' ? (
            <DocumentAskPanel
              document={document}
              provider={targetProvider}
              activeCitation={activeCitation}
              onFocusCitation={handleFocusCitation}
              onAppendReviewerNote={handleAppendReviewerNote}
            />
          ) : rightTab === 'fields' ? (
            <div className="flex-1 overflow-y-auto p-3.5 space-y-2.5">
              {/* 实时确定性业务规则与财务勾稽校验面板 */}
              {liveValidations.length > 0 && (
                <div
                  className={`rounded-xl border p-2.5 text-xs space-y-1.5 ${
                    failedValidations.length > 0
                      ? 'bg-rose-50/80 border-rose-200 text-rose-900'
                      : 'bg-emerald-50/80 border-emerald-200 text-emerald-900'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5 font-semibold">
                      {failedValidations.length > 0 ? (
                        <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0" />
                      ) : (
                        <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
                      )}
                      <span>
                        {failedValidations.length > 0
                          ? locale === 'zh'
                            ? `业务规则与财务勾稽告警 (${failedValidations.length}/${liveValidations.length} 异常)`
                            : `Business Validation Alert (${failedValidations.length}/${liveValidations.length} failed)`
                          : locale === 'zh'
                            ? `业务规则与财务勾稽全部通过 (${liveValidations.length}/${liveValidations.length})`
                            : `All Business & Math Checks Passed (${liveValidations.length}/${liveValidations.length})`}
                      </span>
                    </div>
                  </div>

                  <div className="space-y-1">
                    {liveValidations.map((vr) => (
                      <div
                        key={vr.rule_id}
                        className={`rounded-lg px-2.5 py-1.5 flex flex-wrap items-center justify-between gap-1.5 text-[11px] ${
                          vr.passed
                            ? 'bg-white/75 text-emerald-800 border border-emerald-200/70'
                            : 'bg-white text-rose-800 border border-rose-200 shadow-2xs'
                        }`}
                      >
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span
                            className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                              vr.passed ? 'bg-emerald-500' : 'bg-rose-500 animate-pulse'
                            }`}
                          />
                          <span className="font-medium break-words">
                            {locale === 'zh' ? vr.message_zh : vr.message_en}
                          </span>
                        </div>
                        {!vr.passed && vr.involved_keys.length > 0 && (
                          <div className="flex items-center gap-1 shrink-0">
                            {vr.involved_keys.map((k) => (
                              <button
                                key={k}
                                type="button"
                                onClick={() => handleSelectField(k, 'form', true)}
                                className="px-1.5 py-0.5 rounded bg-rose-100 hover:bg-rose-200 text-rose-800 text-[10px] font-semibold transition cursor-pointer"
                              >
                                {localizeFieldLabel(k, k)}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {displayedFields.map((field) => {
                const isActive = field.key === activeFieldKey;
                const isEdited = field.modified;
                const isReviewed = field.reviewed;
                const isLowConf = field.confidence < LOW_CONF_THRESHOLD;
                const hasValidationErr = validationErrorKeys.has(field.key);
                const confPercent = Math.round(field.confidence * 100);
                const meta = schemaMap[field.key];
                const displayLabel = localizeFieldLabel(field.key, field.label);
                const displayDesc = localizeFieldDesc(field.key, meta?.description);
                const isTableField = field.field_type === 'table';
                const tableRows: Record<string, unknown>[] = Array.isArray(field.value)
                  ? field.value
                  : [];
                const tableCols: TableColumnDef[] =
                  meta?.columns && meta.columns.length > 0
                    ? meta.columns
                    : [
                        { key: 'description', label: locale === 'zh' ? '项目名称' : 'Description', type: 'text' },
                        { key: 'qty', label: locale === 'zh' ? '数量' : 'Qty', type: 'number' },
                        { key: 'unit_price', label: locale === 'zh' ? '单价' : 'Unit Price', type: 'currency' },
                        { key: 'amount', label: locale === 'zh' ? '金额' : 'Amount', type: 'currency' },
                      ];
                const strValue = toStr(field.value);
                const aiOrigValue = toStr(aiFieldsMap[field.key]?.value);
                const isLongText =
                  !isTableField &&
                  (strValue.length > 36 ||
                    field.key.includes('clause') ||
                    field.key.includes('terms') ||
                    field.key.includes('skills'));

                let cardStyle = 'bg-white border-slate-200 hover:border-slate-300';
                if (hasValidationErr) {
                  cardStyle = isActive
                    ? 'bg-rose-50/70 border-rose-400 ring-2 ring-rose-500/20 shadow-xs'
                    : 'bg-rose-50/40 border-rose-300 hover:border-rose-400';
                } else if (isEdited) {
                  cardStyle = isActive
                    ? 'bg-violet-50/50 border-violet-400 ring-2 ring-violet-500/20 shadow-xs'
                    : 'bg-violet-50/30 border-violet-200 hover:border-violet-300';
                } else if (isLowConf && !isReviewed) {
                  cardStyle = isActive
                    ? 'bg-amber-50/75 border-amber-400 ring-2 ring-amber-400/25 shadow-xs'
                    : 'bg-amber-50/35 border-amber-200 hover:border-amber-300';
                } else if (isActive) {
                  cardStyle = 'bg-white border-indigo-400 ring-2 ring-indigo-500/20 shadow-xs';
                } else if (isReviewed) {
                  cardStyle = 'bg-emerald-50/20 border-emerald-200/80 hover:border-emerald-300';
                }

                return (
                  <div
                    key={field.key}
                    ref={(el) => {
                      fieldRowRefs.current[field.key] = el;
                    }}
                    onClick={() => handleSelectField(field.key, 'form')}
                    className={`rounded-xl p-3 border transition cursor-pointer ${cardStyle}`}
                  >
                    {/* 字段标题行 */}
                    <div className="flex items-center justify-between gap-2 mb-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span className="text-xs font-semibold text-slate-800 truncate">
                          {displayLabel}
                        </span>
                        {meta?.required && (
                          <span className="text-rose-500 text-xs font-bold">*</span>
                        )}
                        {isEdited && (
                          <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-violet-100 text-violet-700 border border-violet-200 shrink-0">
                            {t('editedBadge')}
                          </span>
                        )}
                      </div>

                      <div
                        className="flex items-center gap-1 shrink-0"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {/* 页码坐标徽章 */}
                        <button
                          type="button"
                          onClick={() => handleSelectField(field.key, 'form')}
                          className={`inline-flex items-center gap-0.5 text-[10px] font-medium px-1.5 py-0.5 rounded border cursor-pointer ${
                            field.bbox
                              ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                              : 'bg-slate-100 text-slate-400 border-slate-200'
                          }`}
                          title={
                            field.bbox
                              ? t('locatedPageTooltip', { page: field.page })
                              : t('unlocatedTooltip')
                          }
                        >
                          {field.bbox ? (
                            <Crosshair className="w-2.5 h-2.5" />
                          ) : (
                            <MapPin className="w-2.5 h-2.5" />
                          )}
                          P{field.page}
                        </button>

                        {/* 置信度徽章 */}
                        <span
                          className={`inline-flex items-center text-[10px] font-semibold px-1.5 py-0.5 rounded border tabular-nums ${
                            isLowConf && !isReviewed
                              ? 'bg-amber-100 text-amber-800 border-amber-300'
                              : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                          }`}
                        >
                          {isLowConf && !isReviewed ? t('needsReviewPrefix') : ''}
                          {confPercent}%
                        </span>

                        {/* 一键还原 AI 原值 */}
                        {isEdited && !isLocked && (
                          <button
                            type="button"
                            onClick={() => handleRevertSingleField(field.key)}
                            title={t('revertFieldTooltip')}
                            className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded border border-violet-200 bg-white hover:bg-violet-50 text-violet-700 text-[10px] font-medium cursor-pointer"
                          >
                            <RotateCcw className="w-2.5 h-2.5" />
                            {t('revertShort')}
                          </button>
                        )}

                        {/* 一键勾选确认无误 */}
                        <button
                          type="button"
                          disabled={isLocked}
                          onClick={() => handleToggleReviewed(field.key)}
                          title={t('markConfirmTooltip')}
                          className={`inline-flex items-center justify-center w-6 h-5 rounded border transition cursor-pointer disabled:cursor-default ${
                            isReviewed
                              ? 'bg-emerald-600 border-emerald-600 text-white'
                              : 'bg-white border-slate-300 text-slate-400 hover:border-emerald-400 hover:text-emerald-600'
                          }`}
                        >
                          <Check className="w-3 h-3" />
                        </button>
                      </div>
                    </div>

                    {/* 输入框 / 多行明细表（Line Items） */}
                    {isTableField ? (
                      <div
                        className="space-y-2"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
                          <table className="w-full text-left border-collapse text-[11px]">
                            <thead>
                              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 font-semibold">
                                <th className="py-1.5 px-2 w-7 text-center">#</th>
                                {tableCols.map((col) => (
                                  <th key={col.key} className="py-1.5 px-2 whitespace-nowrap">
                                    {locale === 'en'
                                      ? col.key === 'description'
                                        ? 'Description'
                                        : col.key === 'qty'
                                          ? 'Qty'
                                          : col.key === 'unit_price'
                                            ? 'Unit Price'
                                            : col.key === 'amount'
                                              ? 'Amount'
                                              : col.label
                                      : col.label}
                                  </th>
                                ))}
                                {!isLocked && <th className="py-1.5 px-1.5 w-7" />}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {tableRows.map((row, rowIdx) => {
                                const rowBbox = Array.isArray(row._bbox)
                                  ? (row._bbox as [number, number, number, number])
                                  : null;
                                const rowPage =
                                  typeof row._page === 'number' ? row._page : field.page;
                                return (
                                  <tr
                                    key={`${field.key}_row_${rowIdx}`}
                                    onClick={() => {
                                      if (rowBbox) {
                                        handleFocusCitation({
                                          index: rowIdx + 1,
                                          page: rowPage,
                                          quote: String(row[tableCols[0]?.key] ?? ''),
                                          bbox: rowBbox,
                                          label: `${displayLabel} #${rowIdx + 1}`,
                                        });
                                      } else {
                                        handleSelectField(field.key, 'form');
                                      }
                                    }}
                                    className="hover:bg-indigo-50/40 transition cursor-pointer"
                                  >
                                    <td className="py-1 px-1.5 text-center text-slate-400 font-mono">
                                      <span
                                        title={
                                          rowBbox
                                            ? locale === 'zh'
                                              ? '点击定位此行原文'
                                              : 'Click to highlight row on document'
                                            : ''
                                        }
                                        className={rowBbox ? 'text-indigo-600 font-semibold' : ''}
                                      >
                                        {rowIdx + 1}
                                      </span>
                                    </td>
                                    {tableCols.map((col) => (
                                      <td key={col.key} className="py-1 px-1">
                                        <input
                                          type="text"
                                          disabled={isLocked}
                                          value={String(row[col.key] ?? '')}
                                          onChange={(e) => {
                                            const next = tableRows.map((r, idx) =>
                                              idx === rowIdx
                                                ? { ...r, [col.key]: e.target.value }
                                                : r
                                            );
                                            handleTableRowsChange(field.key, next);
                                          }}
                                          className={`w-full h-7 px-1.5 rounded border border-transparent hover:border-slate-200 focus:border-indigo-400 focus:bg-white bg-transparent text-[11px] text-slate-800 focus:outline-none disabled:text-slate-500 ${
                                            col.type === 'number' || col.type === 'currency'
                                              ? 'text-right font-mono min-w-14'
                                              : 'min-w-28'
                                          }`}
                                        />
                                      </td>
                                    ))}
                                    {!isLocked && (
                                      <td className="py-1 px-1 text-center">
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            const next = tableRows.filter((_, idx) => idx !== rowIdx);
                                            handleTableRowsChange(field.key, next);
                                          }}
                                          className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition cursor-pointer"
                                          title={locale === 'zh' ? '删除此行' : 'Delete row'}
                                        >
                                          <Trash2 className="w-3 h-3" />
                                        </button>
                                      </td>
                                    )}
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>

                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <div className="flex items-center gap-1.5 text-slate-500">
                            <Table2 className="w-3.5 h-3.5 text-indigo-500" />
                            <span>
                              {locale === 'zh'
                                ? `共 ${tableRows.length} 行（点击任意行高亮左侧原文）`
                                : `${tableRows.length} row(s) — click any row to highlight source`}
                            </span>
                          </div>
                          {!isLocked && (
                            <button
                              type="button"
                              onClick={() => {
                                const blankRow: Record<string, unknown> = {
                                  _page: field.page,
                                  _bbox: null,
                                };
                                for (const col of tableCols) {
                                  blankRow[col.key] =
                                    col.type === 'number'
                                      ? '1'
                                      : col.type === 'currency'
                                        ? '0.00'
                                        : '';
                                }
                                handleTableRowsChange(field.key, [...tableRows, blankRow]);
                              }}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 font-semibold transition cursor-pointer"
                            >
                              <Plus className="w-3 h-3" />
                              {locale === 'zh' ? '新增明细行' : 'Add Row'}
                            </button>
                          )}
                        </div>
                      </div>
                    ) : isLongText ? (
                      <textarea
                        ref={(el) => {
                          inputRefs.current[field.key] = el;
                        }}
                        rows={2}
                        disabled={isLocked}
                        value={strValue}
                        onFocus={() => handleSelectField(field.key, 'form')}
                        onChange={(e) => handleFieldValueChange(field.key, e.target.value)}
                        onKeyDown={(e) => {
                          if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !isLocked) {
                            e.preventDefault();
                            if (!field.reviewed) handleToggleReviewed(field.key);
                            jumpToNextFlagged();
                          }
                        }}
                        placeholder={t('inputPlaceholder', { label: displayLabel })}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 leading-relaxed focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 resize-y disabled:bg-slate-50 disabled:text-slate-600"
                      />
                    ) : (
                      <input
                        ref={(el) => {
                          inputRefs.current[field.key] = el;
                        }}
                        type="text"
                        disabled={isLocked}
                        value={strValue}
                        onFocus={() => handleSelectField(field.key, 'form')}
                        onChange={(e) => handleFieldValueChange(field.key, e.target.value)}
                        onKeyDown={(e) => {
                          if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && !isLocked) {
                            e.preventDefault();
                            if (!field.reviewed) handleToggleReviewed(field.key);
                            jumpToNextFlagged();
                          }
                        }}
                        placeholder={t('inputPlaceholder', { label: displayLabel })}
                        className="w-full h-8.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-900 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 disabled:bg-slate-50 disabled:text-slate-600"
                      />
                    )}

                    {/* 实时 Inline 红绿 Diff 对比条 */}
                    {isEdited && (
                      <div className="mt-2 rounded-lg border border-violet-200/80 bg-white p-2 text-[11px] space-y-1">
                        <div className="flex items-start gap-1.5">
                          <span className="px-1.5 py-0.5 rounded bg-rose-100 text-rose-700 font-semibold shrink-0 text-[10px]">
                            {t('aiOriginalLabel')}
                          </span>
                          <span className="line-through text-rose-700/90 bg-rose-50 px-1.5 py-0.5 rounded break-all">
                            {aiOrigValue || t('emptyValuePlaceholder')}
                          </span>
                        </div>
                        <div className="flex items-start gap-1.5">
                          <span className="px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-700 font-semibold shrink-0 text-[10px]">
                            {t('humanFixedLabel')}
                          </span>
                          <span className="text-emerald-800 bg-emerald-50 font-medium px-1.5 py-0.5 rounded break-all">
                            {strValue || t('emptyValuePlaceholder')}
                          </span>
                        </div>
                      </div>
                    )}

                    {displayDesc && isActive && !isEdited && (
                      <p className="mt-1.5 text-[11px] text-slate-400">
                        {t('ruleHint', { desc: displayDesc })}
                      </p>
                    )}
                  </div>
                );
              })}

              {displayedFields.length === 0 && (
                <div className="rounded-xl bg-white border border-slate-200 p-8 text-center text-xs text-slate-500">
                  {t('noFilteredFields')}
                </div>
              )}
            </div>
          ) : (
            /* Tab 2: Diff 审计视图 */
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              {/* 3 个实时质量指标卡 */}
              <div className="grid grid-cols-3 gap-2.5">
                <div className="rounded-xl bg-white border border-slate-200 p-3">
                  <div className="text-[11px] text-slate-500">{t('metricAiAccuracy')}</div>
                  <div className="text-lg font-bold text-indigo-700 tabular-nums mt-0.5">
                    {liveAccuracyPct}%
                  </div>
                </div>
                <div className="rounded-xl bg-white border border-slate-200 p-3">
                  <div className="text-[11px] text-slate-500">{t('metricEditedCount')}</div>
                  <div className="text-lg font-bold text-violet-700 tabular-nums mt-0.5">
                    {editedCount} / {totalCount}
                  </div>
                </div>
                <div className="rounded-xl bg-white border border-slate-200 p-3">
                  <div className="text-[11px] text-slate-500">{t('metricReviewProgress')}</div>
                  <div className="text-lg font-bold text-emerald-700 tabular-nums mt-0.5">
                    {reviewedCount} / {totalCount}
                  </div>
                </div>
              </div>

              {/* Diff 清单 */}
              {liveDiffs.length === 0 ? (
                <div className="rounded-2xl bg-white border border-dashed border-slate-300 p-7 text-center space-y-2">
                  <FileDiff className="w-8 h-8 text-slate-300 mx-auto" />
                  <p className="text-xs font-semibold text-slate-700">{t('diffEmptyTitle')}</p>
                  <p className="text-[11px] text-slate-500 max-w-xs mx-auto">
                    {t('diffEmptySubtitle')}
                  </p>
                </div>
              ) : (
                <div className="space-y-2.5">
                  {liveDiffs.map((diff) => (
                    <div
                      key={diff.key}
                      onClick={() => handleSelectField(diff.key, 'form')}
                      className="rounded-xl bg-white border border-violet-200 hover:border-violet-400 p-3 space-y-2 transition cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="text-xs font-semibold text-slate-800 truncate">
                            {diff.label}
                          </span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                            P{diff.page}
                          </span>
                        </div>
                        <div
                          className="flex items-center gap-1.5 shrink-0"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => handleSelectField(diff.key, 'form')}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 cursor-pointer"
                          >
                            <Crosshair className="w-3 h-3" />
                            {t('clickToLocateOriginal')}
                          </button>
                          {!isLocked && (
                            <button
                              type="button"
                              onClick={() => handleRevertSingleField(diff.key)}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-violet-50 hover:bg-violet-100 text-violet-700 cursor-pointer"
                            >
                              <RotateCcw className="w-3 h-3" />
                              {t('revertShort')}
                            </button>
                          )}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="line-through px-2 py-1 rounded bg-rose-50 text-rose-700 border border-rose-200 break-all">
                          {diff.oldValue || t('emptyValuePlaceholder')}
                        </span>
                        <ArrowRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        <span className="font-semibold px-2 py-1 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 break-all">
                          {diff.newValue || t('emptyValuePlaceholder')}
                        </span>
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* 审核备注与全部重置 */}
              <div className="rounded-xl bg-white border border-slate-200 p-3.5 space-y-2.5">
                <label className="block text-xs font-semibold text-slate-700">
                  {t('reviewerNoteLabel')}
                </label>
                <textarea
                  rows={3}
                  disabled={isLocked}
                  value={reviewerNote}
                  onChange={(e) => {
                    setReviewerNote(e.target.value);
                    setDirty(true);
                  }}
                  placeholder={t('reviewerNotePlaceholder')}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 disabled:bg-slate-50"
                />
                {!isLocked && editedCount > 0 && (
                  <div className="flex justify-end">
                    <button
                      type="button"
                      disabled={savingReview}
                      onClick={() => void onResetReview()}
                      className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-rose-600 hover:bg-rose-50 border border-rose-200 transition cursor-pointer"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      {t('resetAllToAi')}
                    </button>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 底部审核工作流操作栏（在 Ask AI 对话视图下隐藏以释放聊天空间） */}
          {rightTab !== 'ask' && (
          <div className="px-3.5 py-2.5 bg-white border-t border-slate-200 space-y-2 shrink-0">
            <div className="flex items-center justify-between text-[11px]">
              <div className="flex items-center gap-2 text-slate-600">
                <span className="font-medium tabular-nums">
                  {reviewedCount}/{totalCount} {t('confirmedBadge')}
                </span>
                {editedCount > 0 && (
                  <span className="text-violet-700 font-semibold">
                    · {editedCount} {t('editedBadge')}
                  </span>
                )}
                {lowConfCount > 0 && (
                  <span className="inline-flex items-center gap-0.5 text-amber-700">
                    · <AlertTriangle className="w-3 h-3" /> {lowConfCount}
                  </span>
                )}
              </div>

              <span
                className={`text-[11px] font-medium ${
                  dirty ? 'text-amber-600' : 'text-emerald-600'
                }`}
              >
                {dirty ? t('unsavedChanges') : t('allSaved')}
              </span>
            </div>

            {!isLocked ? (
              <div className="flex items-center justify-between gap-2">
                <button
                  type="button"
                  disabled={savingReview}
                  onClick={() => void triggerSubmit('save_draft')}
                  className="inline-flex items-center justify-center gap-1.5 h-9 px-3 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                >
                  {savingReview ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Save className="w-3.5 h-3.5" />
                  )}
                  {t('saveDraft')}
                </button>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    disabled={savingReview}
                    onClick={() => void triggerSubmit('reject')}
                    className="inline-flex items-center justify-center gap-1.5 h-9 px-3 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    {t('rejectDoc')}
                  </button>

                  <button
                    type="button"
                    disabled={savingReview}
                    onClick={() => void triggerSubmit('approve')}
                    className="inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer disabled:opacity-50"
                  >
                    {savingReview ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <CheckCircle2 className="w-3.5 h-3.5" />
                    )}
                    {t('approveDoc')}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center justify-between text-[11px] text-slate-400">
                <span>{t('shortcutHint')}</span>
              </div>
            )}

            {!isLocked && (
              <div className="hidden xl:block text-[10px] text-slate-400">
                {t('shortcutHint')}
              </div>
            )}
          </div>
          )}
        </div>
      </div>

      {showWebhookModal && (
        <WebhookModal
          documentId={document.id}
          filename={document.filename}
          onClose={() => setShowWebhookModal(false)}
          onDelivered={onWebhookDelivered}
        />
      )}
    </div>
  );
}

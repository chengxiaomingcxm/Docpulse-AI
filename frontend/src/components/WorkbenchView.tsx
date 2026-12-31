import { shipping } from '../lib/product';
import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Cpu,
  Download,
  FileCode2,
  FileSpreadsheet,
  FileText,
  Filter,
  GitCompareArrows,
  Loader2,
  Lock,
  MessageSquareText,
  RefreshCw,
  Save,
  SkipForward,
  Sparkles,
  Unlock,
  Webhook,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type {
  DocumentDetail,
  ExportFormat,
  ReviewAction,
  ReviewFieldPatch,
  SelectableProvider,
  SystemStatus,
} from '../types';
import { DocumentAskPanel } from './DocumentAskPanel';
import { DocumentCanvas } from './DocumentCanvas';
import { WebhookModal } from './WebhookModal';
import { useWorkbenchReview } from './workbench/useWorkbenchReview';
import { WorkbenchDiffPanel } from './workbench/WorkbenchDiffPanel';
import { WorkbenchFieldsPanel } from './workbench/WorkbenchFieldsPanel';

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
  }) => Promise<boolean | undefined>;
  onResetReview: () => Promise<void>;
  onExportDocument: (format: ExportFormat, allowDraft?: boolean) => Promise<void>;
  onWebhookDelivered: () => void;
}

const ENGINE_NAMES: Record<string, string> = {
  gemini: 'Gemini',
  openai: 'OpenAI',
  claude: 'Claude',
  auto: 'Auto',
  demo: 'Demo',
  custom: 'Custom',
};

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
  const { locale, t, localizeTemplateName } = useI18n();
  const [showExportMenu, setShowExportMenu] = useState(false);
  const [showWebhookModal, setShowWebhookModal] = useState(false);

  const review = useWorkbenchReview({
    document,
    reExtracting,
    savingReview,
    exporting,
    onSubmitReview,
    onExportDocument,
  });

  const retryHint =
    locale === 'zh'
      ? '请先重新提取成功，再进行审核。原有字段仅供参考。'
      : 'Retry extraction before review. Previous results are for reference only.';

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
                {locale === 'zh' ? '引擎' : 'Engine'} ·{' '}
                {ENGINE_NAMES[document.provider] ?? document.provider}
                {document.model_name?.trim() && ' (' + document.model_name.trim() + ')'}
              </span>
              <span>{t('metaLatency', { ms: document.processing_ms })}</span>
              <span className="hidden md:inline">
                {t('metaGrounded', { located: review.groundedCount, total: review.totalCount })}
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
              disabled={exporting || savingReview || reExtracting}
              onClick={() => setShowExportMenu((v) => !v)}
              className={`inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border text-xs font-medium transition cursor-pointer disabled:opacity-50 ${
                review.isLocked
                  ? 'border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 font-semibold'
                  : 'border-slate-200 bg-white hover:bg-slate-50 text-slate-700'
              }`}
            >
              {exporting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Download
                  className={`w-3.5 h-3.5 ${
                    review.isLocked ? 'text-emerald-700' : 'text-slate-500'
                  }`}
                />
              )}
              <span>
                {review.isLocked
                  ? locale === 'zh'
                    ? '导出已批准结果'
                    : 'Export Approved'
                  : locale === 'zh'
                    ? '草稿导出'
                    : 'Draft Export'}
              </span>
              <ChevronDown className="w-3 h-3 text-slate-400" />
            </button>
            {showExportMenu && (
              <>
                <div className="fixed inset-0 z-20" onClick={() => setShowExportMenu(false)} />
                <div className="absolute right-0 mt-1.5 w-52 rounded-xl bg-white border border-slate-200 shadow-lg py-1 z-30 text-xs">
                  {!review.isLocked && (
                    <div className="px-3 py-1.5 border-b border-slate-100 bg-amber-50/70 text-[10px] text-amber-800 leading-snug">
                      {locale === 'zh'
                        ? '文档尚未批准，以下导出将标记为「草稿」；建议核对批准后正式交付。'
                        : 'Unapproved document — exports will be tagged as Draft until approved.'}
                    </div>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void review.exportCurrent('xlsx');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-600" />
                    {review.isLocked
                      ? t('exportExcel')
                      : locale === 'zh'
                        ? '导出 Excel 草稿 (.xlsx)'
                        : 'Export Excel Draft (.xlsx)'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void review.exportCurrent('csv');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5 text-blue-600" />
                    {review.isLocked
                      ? t('exportCsv')
                      : locale === 'zh'
                        ? '导出 CSV 草稿 (.csv)'
                        : 'Export CSV Draft (.csv)'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setShowExportMenu(false);
                      void review.exportCurrent('json');
                    }}
                    className="w-full px-3 py-2 text-left hover:bg-slate-50 flex items-center gap-2 text-slate-700 cursor-pointer"
                  >
                    <FileCode2 className="w-3.5 h-3.5 text-violet-600" />
                    {review.isLocked
                      ? t('exportJson')
                      : locale === 'zh'
                        ? '导出 JSON 草稿 (.json)'
                        : 'Export JSON Draft (.json)'}
                  </button>
                </div>
              </>
            )}
          </div>

          {!shipping && (
            <>
              <button
                type="button"
                onClick={() => setShowWebhookModal(true)}
                className="inline-flex items-center gap-1.5 h-8 px-2.5 rounded-lg border border-indigo-200 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 text-xs font-semibold transition cursor-pointer"
              >
                <Webhook className="w-3.5 h-3.5" />
                <span className="hidden sm:inline">{t('webhookBtn')}</span>
              </button>

              <div className="h-4 w-px bg-slate-200 hidden sm:block" />
            </>
          )}

          <div className="flex items-center gap-1.5">
            <Cpu className="w-3.5 h-3.5 text-slate-400 hidden sm:block" />
            <select
              value={review.targetProvider}
              onChange={(e) => review.setTargetProvider(e.target.value as SelectableProvider)}
              disabled={review.isLocked || reExtracting || savingReview}
              title={
                review.isLocked
                  ? locale === 'zh'
                    ? '文档已批准锁定，请先解锁后再重新提取'
                    : 'Approved & locked — unlock before re-extracting'
                  : ''
              }
              className="h-8 px-2.5 text-xs rounded-lg border border-slate-200 bg-slate-50 text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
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
              disabled={review.isLocked || reExtracting || savingReview}
              title={
                review.isLocked
                  ? locale === 'zh'
                    ? '文档已批准锁定，请先解锁后再重新提取'
                    : 'Approved & locked — unlock before re-extracting'
                  : ''
              }
              onClick={() => void onReExtract(review.targetProvider)}
              className="inline-flex items-center gap-1.5 h-8 px-3 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-medium transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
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

      {/* 审核已锁定 / 已驳回 / 失败 状态横幅 */}
      {document.status === 'failed' && (
        <div
          role="alert"
          className="shrink-0 bg-red-50 px-5 py-3 text-sm text-red-800 max-h-36 overflow-auto break-all"
        >
          <strong>
            {locale === 'zh'
              ? '提取失败，请检查引擎配置后重新提取'
              : 'Extraction failed. Check provider settings and retry.'}
          </strong>
          <div>{document.error_message}</div>
        </div>
      )}

      {document.status === 'approved' && (
        <div className="bg-emerald-50 border-b border-emerald-200 px-4 py-2 flex flex-wrap items-center justify-between gap-2 text-xs text-emerald-800 shrink-0">
          <div className="flex items-center gap-2 font-medium">
            <Lock className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
            <span>
              {t('bannerApproved', {
                time: reviewedTimeStr,
                acc: review.liveAccuracyPct,
                edited: review.editedCount,
              })}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={exporting || savingReview || reExtracting}
              onClick={() => void onExportDocument('xlsx', false)}
              className="inline-flex items-center gap-1.5 px-3 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-semibold shadow-2xs transition cursor-pointer disabled:opacity-50"
            >
              {exporting ? (
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <FileSpreadsheet className="w-3.5 h-3.5" />
              )}
              {locale === 'zh' ? '导出已批准 Excel' : 'Export Approved Excel'}
            </button>
            <button
              type="button"
              disabled={savingReview}
              onClick={() => void review.triggerSubmit('reopen')}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-emerald-300 text-emerald-800 hover:bg-emerald-100/70 font-semibold transition cursor-pointer"
            >
              <Unlock className="w-3.5 h-3.5" />
              {t('reopenDoc')}
            </button>
          </div>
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
            onClick={() => void review.triggerSubmit('reopen')}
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
          onClick={() => review.setMobileTab('canvas')}
          className={`py-1.5 rounded-lg text-xs font-semibold transition ${
            review.mobileTab === 'canvas'
              ? 'bg-indigo-600 text-white shadow-xs'
              : 'bg-slate-100 text-slate-600'
          }`}
        >
          {t('tabCanvas', { count: document.page_count })}
        </button>
        <button
          type="button"
          onClick={() => review.setMobileTab('form')}
          className={`py-1.5 rounded-lg text-xs font-semibold transition ${
            review.mobileTab === 'form'
              ? 'bg-indigo-600 text-white shadow-xs'
              : 'bg-slate-100 text-slate-600'
          }`}
        >
          {t('tabForm', { count: review.totalCount })}
        </button>
      </div>

      {/* 核心左右分屏区 */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        <div
          className={`w-full lg:w-[56%] h-full min-h-0 ${
            review.mobileTab === 'canvas' ? 'block' : 'hidden lg:block'
          }`}
        >
          <DocumentCanvas
            pages={document.pages_meta}
            fields={review.liveFields}
            activeFieldKey={review.activeFieldKey}
            selectionNonce={review.selectionNonce}
            activeCitation={review.activeCitation}
            citationNonce={review.citationNonce}
            onSelectField={(key, src) => review.handleSelectField(key, src)}
          />
        </div>

        <div
          className={`w-full lg:w-[44%] h-full min-h-0 flex flex-col bg-slate-50 ${
            review.mobileTab === 'form' ? 'flex' : 'hidden lg:flex'
          }`}
        >
          <div className="px-3.5 py-2 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 shrink-0">
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium">
              <button
                type="button"
                onClick={() => review.setRightTab('fields')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  review.rightTab === 'fields'
                    ? 'bg-white text-indigo-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Sparkles className="w-3.5 h-3.5" />
                {t('tabFieldsReview', { count: review.totalCount })}
              </button>
              <button
                type="button"
                onClick={() => review.setRightTab('diff')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  review.rightTab === 'diff'
                    ? 'bg-white text-violet-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <GitCompareArrows className="w-3.5 h-3.5" />
                {t('tabDiffAudit', { count: review.editedCount })}
              </button>
              <button
                type="button"
                onClick={() => review.setRightTab('ask')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md transition cursor-pointer ${
                  review.rightTab === 'ask'
                    ? 'bg-white text-cyan-700 shadow-2xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <MessageSquareText className="w-3.5 h-3.5" />
                {t('tabAskAi')}
              </button>
            </div>

            <div className="flex items-center gap-1.5">
              {review.rightTab === 'fields' && (
                <>
                  <button
                    type="button"
                    onClick={review.jumpToNextFlagged}
                    title={t('nextFlaggedTooltip')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md text-[11px] font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100 transition cursor-pointer"
                  >
                    <SkipForward className="w-3 h-3" />
                    {t('nextFlaggedBtn')}
                  </button>

                  <button
                    type="button"
                    onClick={() => review.setOnlyLowConf((v) => !v)}
                    className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border transition cursor-pointer ${
                      review.onlyLowConf
                        ? 'bg-amber-50 text-amber-800 border-amber-300'
                        : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                    }`}
                  >
                    <Filter className="w-3 h-3" />
                    <span className="hidden sm:inline">
                      {review.onlyLowConf ? t('showAllFields') : t('onlyLowConfFields')}
                    </span>
                    {review.lowConfCount > 0 && !review.onlyLowConf && (
                      <span className="px-1 rounded bg-amber-100 text-amber-800 text-[10px]">
                        {review.lowConfCount}
                      </span>
                    )}
                  </button>
                </>
              )}
            </div>
          </div>

          {review.rightTab === 'ask' ? (
            <DocumentAskPanel
              document={document}
              provider={review.targetProvider}
              activeCitation={review.activeCitation}
              onFocusCitation={review.handleFocusCitation}
              onAppendReviewerNote={review.handleAppendReviewerNote}
            />
          ) : review.rightTab === 'fields' ? (
            <WorkbenchFieldsPanel
              isLocked={review.isLocked}
              canEdit={review.canEdit}
              failed={review.failed}
              retryHint={retryHint}
              displayedFields={review.displayedFields}
              activeFieldKey={review.activeFieldKey}
              aiFieldsMap={review.aiFieldsMap}
              schemaMap={review.schemaMap}
              liveValidations={review.liveValidations}
              validationErrorKeys={review.validationErrorKeys}
              tableCellIssuesMap={review.tableCellIssuesMap}
              exceptionItems={review.exceptionItems}
              blockingExceptions={review.blockingExceptions}
              registerFieldRowRef={review.registerFieldRowRef}
              registerInputRef={review.registerInputRef}
              registerTableCellRef={review.registerTableCellRef}
              onSelectField={review.handleSelectField}
              onFocusCitation={review.handleFocusCitation}
              onFocusException={review.handleFocusException}
              onFieldValueChange={review.handleFieldValueChange}
              onTableRowsChange={review.handleTableRowsChange}
              onToggleReviewed={review.handleToggleReviewed}
              onRevertSingleField={review.handleRevertSingleField}
              onJumpToNextFlagged={review.jumpToNextFlagged}
            />
          ) : (
            <WorkbenchDiffPanel
              liveAccuracyPct={review.liveAccuracyPct}
              editedCount={review.editedCount}
              totalCount={review.totalCount}
              reviewedCount={review.reviewedCount}
              liveDiffs={review.liveDiffs}
              reviewerNote={review.reviewerNote}
              canEdit={review.canEdit}
              savingReview={savingReview}
              onSelectField={review.handleSelectField}
              onRevertSingleField={review.handleRevertSingleField}
              onReviewerNoteChange={review.handleReviewerNoteChange}
              onResetReview={onResetReview}
            />
          )}

          {review.rightTab !== 'ask' && (
            <div className="px-3.5 py-2.5 bg-white border-t border-slate-200 space-y-2 shrink-0">
              <div className="flex items-center justify-between text-[11px]">
                <div className="flex items-center gap-2 text-slate-600">
                  <span className="font-medium tabular-nums">
                    {review.reviewedCount}/{review.totalCount} {t('confirmedBadge')}
                  </span>
                  {review.editedCount > 0 && (
                    <span className="text-violet-700 font-semibold">
                      · {review.editedCount} {t('editedBadge')}
                    </span>
                  )}
                  {review.lowConfCount > 0 && (
                    <span className="inline-flex items-center gap-0.5 text-amber-700">
                      · <AlertTriangle className="w-3 h-3" /> {review.lowConfCount}
                    </span>
                  )}
                </div>

                <span
                  className={`text-[11px] font-medium ${
                    review.dirty ? 'text-amber-600' : 'text-emerald-600'
                  }`}
                >
                  {review.dirty ? t('unsavedChanges') : t('allSaved')}
                </span>
              </div>

              {review.canEdit && review.blockingExceptions.length > 0 && (
                <div className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-rose-50 border border-rose-200 text-[11px] text-rose-700">
                  <span className="truncate font-medium">
                    {locale === 'zh'
                      ? `存在 ${review.blockingExceptions.length} 项阻断异常（校验或必填项），处理后方可批准`
                      : `${review.blockingExceptions.length} blocking issue(s) (validation / required) must be resolved before approval`}
                  </span>
                  <button
                    type="button"
                    onClick={() => review.handleFocusException(review.blockingExceptions[0])}
                    className="shrink-0 font-semibold underline hover:text-rose-900 cursor-pointer"
                  >
                    {locale === 'zh' ? '去处理' : 'Fix now'}
                  </button>
                </div>
              )}

              {review.failed ? (
                <p className="text-sm text-red-700">{retryHint}</p>
              ) : review.canEdit ? (
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    disabled={savingReview}
                    onClick={() => void review.triggerSubmit('save_draft')}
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
                      onClick={() => void review.triggerSubmit('reject')}
                      className="inline-flex items-center justify-center gap-1.5 h-9 px-3 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      {t('rejectDoc')}
                    </button>

                    <button
                      type="button"
                      disabled={savingReview || review.blockingExceptions.length > 0}
                      title={
                        review.blockingExceptions.length > 0
                          ? locale === 'zh'
                            ? `请先处理上方 ${review.blockingExceptions.length} 项阻断异常后再批准`
                            : `Resolve ${review.blockingExceptions.length} blocking issue(s) before approving`
                          : ''
                      }
                      onClick={() => void review.triggerSubmit('approve')}
                      className="inline-flex items-center justify-center gap-1.5 h-9 px-4 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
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

              {review.canEdit && (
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

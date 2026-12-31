import {
  Check,
  Crosshair,
  MapPin,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { useI18n } from '../../i18n';
import type {
  ExtractedFieldItem,
  QACitationItem,
  TableColumnDef,
  ValidationResultItem,
} from '../../types';
import {
  LOW_CONF_THRESHOLD,
  toStr,
  type FieldSchemaMeta,
  type ReviewExceptionItem,
} from './useWorkbenchReview';
import { WorkbenchTableField } from './WorkbenchTableField';

interface WorkbenchFieldsPanelProps {
  isLocked: boolean;
  canEdit: boolean;
  failed: boolean;
  retryHint: string;
  displayedFields: ExtractedFieldItem[];
  activeFieldKey: string | null;
  aiFieldsMap: Record<string, ExtractedFieldItem>;
  schemaMap: Record<string, FieldSchemaMeta>;
  liveValidations: ValidationResultItem[];
  validationErrorKeys: Set<string>;
  tableCellIssuesMap: Record<string, 'missing' | 'invalid'>;
  exceptionItems: ReviewExceptionItem[];
  blockingExceptions: ReviewExceptionItem[];
  registerFieldRowRef: (fieldKey: string, el: HTMLDivElement | null) => void;
  registerInputRef: (
    fieldKey: string,
    el: HTMLInputElement | HTMLTextAreaElement | null
  ) => void;
  registerTableCellRef: (cellKey: string, el: HTMLInputElement | null) => void;
  onSelectField: (fieldKey: string, source: 'canvas' | 'form', shouldFocusInput?: boolean) => void;
  onFocusCitation: (citation: QACitationItem) => void;
  onFocusException: (item: ReviewExceptionItem) => void;
  onFieldValueChange: (fieldKey: string, nextValue: string) => void;
  onTableRowsChange: (fieldKey: string, nextRows: Record<string, unknown>[]) => void;
  onToggleReviewed: (fieldKey: string) => void;
  onRevertSingleField: (fieldKey: string) => void;
  onJumpToNextFlagged: () => void;
}

/**
 * 工作台字段校对 Tab：汇总待处理异常清单、逐字段表单卡片与内联红绿 Diff。
 */
export function WorkbenchFieldsPanel({
  isLocked,
  canEdit,
  failed,
  retryHint,
  displayedFields,
  activeFieldKey,
  aiFieldsMap,
  schemaMap,
  liveValidations,
  validationErrorKeys,
  tableCellIssuesMap,
  exceptionItems,
  blockingExceptions,
  registerFieldRowRef,
  registerInputRef,
  registerTableCellRef,
  onSelectField,
  onFocusCitation,
  onFocusException,
  onFieldValueChange,
  onTableRowsChange,
  onToggleReviewed,
  onRevertSingleField,
  onJumpToNextFlagged,
}: WorkbenchFieldsPanelProps) {
  const { locale, t, localizeFieldLabel, localizeFieldDesc } = useI18n();

  return (
    <div className="flex-1 overflow-y-auto p-3.5 space-y-2.5">
      {/* 统一可逐项处理的异常清单 */}
      {!isLocked && (exceptionItems.length > 0 || liveValidations.length > 0) && (
        <div
          className={`rounded-xl border p-2.5 text-xs space-y-2 ${
            exceptionItems.length > 0
              ? blockingExceptions.length > 0
                ? 'bg-rose-50/85 border-rose-200 text-rose-900'
                : 'bg-amber-50/85 border-amber-200 text-amber-900'
              : 'bg-emerald-50/85 border-emerald-200 text-emerald-900'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 font-semibold">
              {exceptionItems.length > 0 ? (
                <ShieldAlert
                  className={`w-4 h-4 shrink-0 ${
                    blockingExceptions.length > 0 ? 'text-rose-600' : 'text-amber-600'
                  }`}
                />
              ) : (
                <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
              )}
              <span>
                {exceptionItems.length > 0
                  ? locale === 'zh'
                    ? `待处理异常清单 (${exceptionItems.length} 项)`
                    : `Review Exception Checklist (${exceptionItems.length})`
                  : locale === 'zh'
                    ? `全部校验与复核项已通过 (${liveValidations.length}/${liveValidations.length})，可批准交付`
                    : `All checks cleared (${liveValidations.length}/${liveValidations.length}) — ready to approve`}
              </span>
            </div>
            {exceptionItems.length > 0 && (
              <button
                type="button"
                onClick={() => onFocusException(exceptionItems[0])}
                className="px-2 py-0.5 rounded-md bg-white/90 border border-current/20 text-[10px] font-semibold hover:bg-white transition cursor-pointer shrink-0"
              >
                {locale === 'zh' ? '定位第一项' : 'Jump to first'}
              </button>
            )}
          </div>

          {exceptionItems.length > 0 ? (
            <div className="space-y-1 max-h-48 overflow-y-auto pr-0.5">
              {exceptionItems.map((item) => {
                const badgeText =
                  item.category === 'validation'
                    ? locale === 'zh'
                      ? '勾稽异常'
                      : 'Validation'
                    : item.category === 'missing'
                      ? locale === 'zh'
                        ? '缺失/未识别'
                        : 'Missing'
                      : locale === 'zh'
                        ? '低置信度'
                        : 'Low Conf';
                const badgeClass =
                  item.category === 'validation'
                    ? 'bg-rose-100 text-rose-700 border-rose-200'
                    : item.category === 'missing'
                      ? 'bg-orange-100 text-orange-800 border-orange-200'
                      : 'bg-amber-100 text-amber-800 border-amber-200';

                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => onFocusException(item)}
                    className="w-full text-left rounded-lg px-2.5 py-1.5 bg-white hover:bg-indigo-50/40 border border-slate-200/90 hover:border-indigo-300 flex items-start justify-between gap-2 text-[11px] transition cursor-pointer shadow-2xs"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span
                          className={`inline-flex px-1.5 py-0.2 rounded border text-[10px] font-semibold shrink-0 ${badgeClass}`}
                        >
                          {badgeText}
                        </span>
                        <span className="font-semibold text-slate-800 truncate">{item.title}</span>
                      </div>
                      <p className="text-[11px] text-slate-600 break-words leading-snug">
                        {item.detail}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-0.5 text-[10px] font-semibold text-indigo-600 shrink-0 mt-0.5">
                      <Crosshair className="w-3 h-3" />
                      {locale === 'zh' ? '定位' : 'Locate'}
                    </span>
                  </button>
                );
              })}
            </div>
          ) : (
            <div className="space-y-1">
              {liveValidations.map((vr) => (
                <div
                  key={vr.rule_id}
                  className="rounded-lg px-2.5 py-1.5 flex items-center gap-1.5 text-[11px] bg-white/80 text-emerald-800 border border-emerald-200/70"
                >
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0" />
                  <span className="font-medium break-words">
                    {locale === 'zh' ? vr.message_zh : vr.message_en}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {isLocked && liveValidations.length > 0 && (
        <div className="rounded-xl border p-2.5 text-xs space-y-1.5 bg-emerald-50/80 border-emerald-200 text-emerald-900">
          <div className="flex items-center gap-1.5 font-semibold">
            <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>
              {locale === 'zh'
                ? `已批准并锁定：全部业务规则校验通过 (${liveValidations.length}/${liveValidations.length})`
                : `Approved & Locked: All checks passed (${liveValidations.length}/${liveValidations.length})`}
            </span>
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
        const tableRows: Record<string, unknown>[] = Array.isArray(field.value) ? field.value : [];
        const tableCols: TableColumnDef[] =
          meta?.columns && meta.columns.length > 0
            ? meta.columns
            : [
                {
                  key: 'description',
                  label: locale === 'zh' ? '项目名称' : 'Description',
                  type: 'text',
                },
                { key: 'qty', label: locale === 'zh' ? '数量' : 'Qty', type: 'number' },
                {
                  key: 'unit_price',
                  label: locale === 'zh' ? '单价' : 'Unit Price',
                  type: 'currency',
                },
                { key: 'amount', label: locale === 'zh' ? '金额' : 'Amount', type: 'currency' },
              ];
        const strValue = toStr(field.value);
        const isUnrecognized =
          field.confidence === 0 &&
          (isTableField ? tableRows.length === 0 : strValue.trim() === '');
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
              registerFieldRowRef(field.key, el);
            }}
            onClick={() => onSelectField(field.key, 'form')}
            className={`rounded-xl p-3 border transition cursor-pointer ${cardStyle}`}
          >
            {/* 字段标题行 */}
            <div className="flex items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-1.5 min-w-0">
                <span className="text-xs font-semibold text-slate-800 truncate">
                  {displayLabel}
                </span>
                {meta?.required && <span className="text-rose-500 text-xs font-bold">*</span>}
                {isEdited && (
                  <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-violet-100 text-violet-700 border border-violet-200 shrink-0">
                    {t('editedBadge')}
                  </span>
                )}
              </div>

              <div className="flex items-center gap-1 shrink-0" onClick={(e) => e.stopPropagation()}>
                <button
                  type="button"
                  onClick={() => onSelectField(field.key, 'form')}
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

                <span
                  className={`inline-flex items-center text-[10px] font-semibold px-1.5 py-0.5 rounded border tabular-nums ${
                    isUnrecognized
                      ? 'bg-orange-100 text-orange-800 border-orange-300'
                      : isLowConf && !isReviewed
                        ? 'bg-amber-100 text-amber-800 border-amber-300'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  }`}
                >
                  {isUnrecognized
                    ? locale === 'zh'
                      ? '未识别'
                      : 'Not detected'
                    : `${isLowConf && !isReviewed ? t('needsReviewPrefix') : ''}${confPercent}%`}
                </span>

                {isEdited && canEdit && (
                  <button
                    type="button"
                    onClick={() => onRevertSingleField(field.key)}
                    title={t('revertFieldTooltip')}
                    className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded border border-violet-200 bg-white hover:bg-violet-50 text-violet-700 text-[10px] font-medium cursor-pointer"
                  >
                    <RotateCcw className="w-2.5 h-2.5" />
                    {t('revertShort')}
                  </button>
                )}

                <button
                  type="button"
                  disabled={!canEdit}
                  onClick={() => onToggleReviewed(field.key)}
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

            {isTableField ? (
              <WorkbenchTableField
                field={field}
                displayLabel={displayLabel}
                tableRows={tableRows}
                tableCols={tableCols}
                canEdit={canEdit}
                tableCellIssuesMap={tableCellIssuesMap}
                registerTableCellRef={registerTableCellRef}
                onSelectField={onSelectField}
                onFocusCitation={onFocusCitation}
                onTableRowsChange={onTableRowsChange}
              />
            ) : isLongText ? (
              <textarea
                ref={(el) => {
                  registerInputRef(field.key, el);
                }}
                rows={2}
                disabled={!canEdit}
                value={strValue}
                onFocus={() => onSelectField(field.key, 'form')}
                onChange={(e) => onFieldValueChange(field.key, e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && canEdit) {
                    e.preventDefault();
                    if (!field.reviewed) onToggleReviewed(field.key);
                    onJumpToNextFlagged();
                  }
                }}
                placeholder={t('inputPlaceholder', { label: displayLabel })}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 leading-relaxed focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 resize-y disabled:bg-slate-50 disabled:text-slate-600"
              />
            ) : (
              <input
                ref={(el) => {
                  registerInputRef(field.key, el);
                }}
                type="text"
                disabled={!canEdit}
                value={strValue}
                onFocus={() => onSelectField(field.key, 'form')}
                onChange={(e) => onFieldValueChange(field.key, e.target.value)}
                onKeyDown={(e) => {
                  if ((e.ctrlKey || e.metaKey) && e.key === 'Enter' && canEdit) {
                    e.preventDefault();
                    if (!field.reviewed) onToggleReviewed(field.key);
                    onJumpToNextFlagged();
                  }
                }}
                placeholder={
                  isUnrecognized
                    ? locale === 'zh'
                      ? '未识别，请结合左侧原文手工录入'
                      : 'Not detected — enter from source'
                    : t('inputPlaceholder', { label: displayLabel })
                }
                className="w-full h-8.5 rounded-lg border border-slate-200 bg-white px-2.5 text-xs text-slate-900 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 disabled:bg-slate-50 disabled:text-slate-600"
              />
            )}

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
          {failed ? retryHint : t('noFilteredFields')}
        </div>
      )}
    </div>
  );
}

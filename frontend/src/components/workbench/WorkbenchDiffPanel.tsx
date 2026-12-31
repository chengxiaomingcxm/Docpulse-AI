import { ArrowRight, Crosshair, FileDiff, RotateCcw } from 'lucide-react';
import { useI18n } from '../../i18n';
import type { LiveDiffItem } from './useWorkbenchReview';

interface WorkbenchDiffPanelProps {
  liveAccuracyPct: number;
  editedCount: number;
  totalCount: number;
  reviewedCount: number;
  liveDiffs: LiveDiffItem[];
  reviewerNote: string;
  canEdit: boolean;
  savingReview: boolean;
  onSelectField: (fieldKey: string, source: 'canvas' | 'form', shouldFocusInput?: boolean) => void;
  onRevertSingleField: (fieldKey: string) => void;
  onReviewerNoteChange: (nextNote: string) => void;
  onResetReview: () => Promise<void>;
}

/**
 * 工作台 Diff 审计 Tab：展示实时人工一致率、修订前后对照、审核备注与一键全部还原。
 */
export function WorkbenchDiffPanel({
  liveAccuracyPct,
  editedCount,
  totalCount,
  reviewedCount,
  liveDiffs,
  reviewerNote,
  canEdit,
  savingReview,
  onSelectField,
  onRevertSingleField,
  onReviewerNoteChange,
  onResetReview,
}: WorkbenchDiffPanelProps) {
  const { t } = useI18n();

  return (
    <div className="flex-1 overflow-y-auto p-4 space-y-4">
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

      {liveDiffs.length === 0 ? (
        <div className="rounded-2xl bg-white border border-dashed border-slate-300 p-7 text-center space-y-2">
          <FileDiff className="w-8 h-8 text-slate-300 mx-auto" />
          <p className="text-xs font-semibold text-slate-700">{t('diffEmptyTitle')}</p>
          <p className="text-[11px] text-slate-500 max-w-xs mx-auto">{t('diffEmptySubtitle')}</p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {liveDiffs.map((diff) => (
            <div
              key={diff.key}
              onClick={() => onSelectField(diff.key, 'form')}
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
                    onClick={() => onSelectField(diff.key, 'form')}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-medium bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 cursor-pointer"
                  >
                    <Crosshair className="w-3 h-3" />
                    {t('clickToLocateOriginal')}
                  </button>
                  {canEdit && (
                    <button
                      type="button"
                      onClick={() => onRevertSingleField(diff.key)}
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

      <div className="rounded-xl bg-white border border-slate-200 p-3.5 space-y-2.5">
        <label className="block text-xs font-semibold text-slate-700">
          {t('reviewerNoteLabel')}
        </label>
        <textarea
          rows={3}
          disabled={!canEdit}
          value={reviewerNote}
          onChange={(e) => onReviewerNoteChange(e.target.value)}
          placeholder={t('reviewerNotePlaceholder')}
          className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs text-slate-800 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 disabled:bg-slate-50"
        />
        {canEdit && editedCount > 0 && (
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
  );
}

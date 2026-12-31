import {
  ArrowRight,
  BarChart3,
  Clock,
  Cpu,
  FileCheck2,
  GitCompareArrows,
  Layers,
  Lightbulb,
  Sparkles,
  Target,
  Zap,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type { AnalyticsOverview } from '../types';

interface AnalyticsViewProps {
  analytics: AnalyticsOverview | null;
  onGoToWorkspace: () => void;
}

export function AnalyticsView({
  analytics,
  onGoToWorkspace,
}: AnalyticsViewProps) {
  const { locale, t, localizeTemplateName, localizeFieldLabel } = useI18n();

  if (!analytics || analytics.total_documents === 0) {
    return (
      <main className="flex-1 max-w-5xl w-full mx-auto px-4 lg:px-6 py-12">
        <div className="rounded-3xl bg-white border border-slate-200 p-10 text-center space-y-4 shadow-xs">
          <div className="w-14 h-14 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto">
            <BarChart3 className="w-7 h-7" />
          </div>
          <h2 className="text-lg font-bold text-slate-900">
            {t('noAnalyticsDataTitle')}
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 max-w-md mx-auto leading-relaxed">
            {t('noAnalyticsDataSub')}
          </p>
          <button
            type="button"
            onClick={onGoToWorkspace}
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer"
          >
            <Sparkles className="w-4 h-4" />
            {t('goToWorkspaceBtn')}
          </button>
        </div>
      </main>
    );
  }

  const savedLabel =
    analytics.estimated_minutes_saved >= 60
      ? t('kpiSavedUnitHr', {
          val: (analytics.estimated_minutes_saved / 60).toFixed(1),
        })
      : t('kpiSavedUnitMin', { val: analytics.estimated_minutes_saved.toFixed(1) });

  const maxProviderDocs = Math.max(
    1,
    ...analytics.by_provider.map((p) => p.doc_count)
  );

  return (
    <main className="flex-1 max-w-7xl w-full mx-auto px-4 lg:px-6 py-6 space-y-6">
      {/* 顶部标题 */}
      <section className="space-y-1">
        <h1 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
          <BarChart3 className="w-5 h-5 text-indigo-600" />
          {t('analyticsTitle')}
        </h1>
        <p className="text-xs sm:text-sm text-slate-500">{t('analyticsSubtitle')}</p>
        {(analytics.demo_documents ?? 0) > 0 && (
          <p className="text-[11px] text-amber-700 bg-amber-50 border border-amber-200/80 rounded-lg px-3 py-1.5 inline-block">
            {locale === 'zh'
              ? `当前包含 ${analytics.demo_documents} 份 Demo 演示文档（Demo 数据不计入 Token 消耗与预估 API 费用；人工一致率仅统计已审核通过的文档）。`
              : `Includes ${analytics.demo_documents} demo sample(s) (excluded from token usage & estimated API cost; human agreement is computed over approved documents only).`}
          </p>
        )}
      </section>

      {/* 4 张核心 KPI 指标卡 */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">{t('kpiDocsTitle')}</span>
            <div className="w-8 h-8 rounded-lg bg-blue-50 text-blue-600 flex items-center justify-center">
              <FileCheck2 className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-slate-900 tabular-nums">
            {analytics.total_documents}
          </div>
          <p className="text-[11px] text-slate-500">
            {t('kpiDocsSub', {
              pages: analytics.total_pages,
              approved: analytics.approved_documents,
            })}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">
              {t('kpiAccuracyTitle')}
            </span>
            <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center">
              <Target className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-emerald-700 tabular-nums">
            {analytics.avg_accuracy_pct === null ? '—' : `${analytics.avg_accuracy_pct}%`}
          </div>
          <p className="text-[11px] text-slate-500">
            {t('kpiAccuracySub', {
              fields: analytics.total_fields_extracted,
              edits: analytics.total_human_edits,
            })}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">{t('kpiSavedTitle')}</span>
            <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center">
              <Clock className="w-4 h-4" />
            </div>
          </div>
          <div className="text-2xl font-bold text-indigo-700 tabular-nums">
            {savedLabel}
          </div>
          <p className="text-[11px] text-slate-500">{t('kpiSavedSub')}</p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-slate-500">{t('kpiCostTitle')}</span>
            <div className="w-8 h-8 rounded-lg bg-violet-50 text-violet-600 flex items-center justify-center">
              <Zap className="w-4 h-4" />
            </div>
          </div>
          <div className="flex items-baseline gap-2 tabular-nums">
            <span className="text-2xl font-bold text-slate-900">
              {analytics.avg_latency_ms}ms
            </span>
            <span className="text-xs font-semibold text-violet-700">
              ${analytics.estimated_cost_usd.toFixed(4)}
            </span>
          </div>
          <p className="text-[11px] text-slate-500">
            {t('kpiCostSub', {
              tokens: analytics.total_tokens.toLocaleString(),
              wh: analytics.webhook_deliveries_success,
            })}
          </p>
        </div>
      </section>

      {/* 中部双栏分布：模板维度 + 模型路由维度 */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* 左侧：各业务模板准确率与处理量 */}
        <div className="lg:col-span-7 rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Layers className="w-4 h-4 text-indigo-600" />
            {t('sectionTemplateStats')}
          </h2>

          <div className="space-y-3.5">
            {analytics.by_template.map((item) => (
              <div key={item.template_id} className="space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="font-semibold text-slate-800">
                    {localizeTemplateName(item.template_id, item.template_name)}
                  </div>
                  <div className="flex items-center gap-3 text-[11px] text-slate-500 tabular-nums">
                    <span>{t('docsUnit', { count: item.doc_count })}</span>
                    <span className="text-emerald-700">
                      {t('approvedUnit', { count: item.approved_count })}
                    </span>
                    <span className="font-bold text-indigo-700">
                      {item.avg_accuracy_pct === null ? '—' : `${item.avg_accuracy_pct}%`}
                    </span>
                  </div>
                </div>

                <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-emerald-500 transition-all duration-300"
                    style={{
                      width:
                        item.avg_accuracy_pct === null
                          ? '0%'
                          : `${Math.min(100, Math.max(4, item.avg_accuracy_pct))}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 右侧：多模型引擎分布 */}
        <div className="lg:col-span-5 rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Cpu className="w-4 h-4 text-violet-600" />
            {t('sectionProviderStats')}
          </h2>

          <div className="space-y-3.5">
            {analytics.by_provider.map((p) => {
              const ratio = Math.round((p.doc_count / maxProviderDocs) * 100);
              const barColor =
                p.provider === 'openai'
                  ? 'from-emerald-500 to-teal-600'
                  : p.provider === 'gemini'
                    ? 'from-blue-500 to-indigo-600'
                    : p.provider === 'claude'
                      ? 'from-amber-500 to-orange-600'
                      : p.provider === 'custom'
                        ? 'from-violet-500 to-purple-600'
                        : 'from-slate-500 to-slate-700';

              return (
                <div
                  key={p.provider}
                  className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3 space-y-2"
                >
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-semibold uppercase tracking-wide text-slate-800">
                      {p.provider}
                    </span>
                    <span className="font-semibold text-slate-700 tabular-nums">
                      {t('docsUnit', { count: p.doc_count })}
                    </span>
                  </div>

                  <div className="h-2 w-full rounded-full bg-slate-200/80 overflow-hidden">
                    <div
                      className={`h-full rounded-full bg-gradient-to-r ${barColor}`}
                      style={{ width: `${Math.max(8, ratio)}%` }}
                    />
                  </div>

                  <div className="flex items-center justify-between text-[11px] text-slate-500 font-mono">
                    <span>
                      {t('avgLatencyLabel')}: {p.avg_latency_ms}ms
                    </span>
                    <span>{p.total_tokens.toLocaleString()} tokens</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 底部：高频人工 Diff 纠错字段（Prompt 迭代洞察） */}
      <section className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="space-y-1">
          <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <GitCompareArrows className="w-4 h-4 text-violet-600" />
            {t('sectionTopEdited')}
          </h2>
          <p className="text-xs text-slate-500">{t('sectionTopEditedSub')}</p>
        </div>

        {analytics.top_edited_fields.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-6 text-center text-xs text-slate-500">
            {t('noEditsYetHint')}
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {analytics.top_edited_fields.map((item) => (
              <div
                key={item.field_key}
                className="rounded-xl border border-violet-200/80 bg-violet-50/25 p-3.5 space-y-2"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="text-xs font-semibold text-slate-900 truncate">
                      {localizeFieldLabel(item.field_key, item.field_label)}
                    </span>
                    <code className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500">
                      {item.field_key}
                    </code>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-violet-100 text-violet-700 border border-violet-200">
                      {t('editsTimesBadge', { count: item.edit_count })}
                    </span>
                    <span className="hidden sm:inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                      <Lightbulb className="w-3 h-3" />
                      {t('promptTipBadge')}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="line-through px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 break-all">
                    {item.sample_old || '(empty)'}
                  </span>
                  <ArrowRight className="w-3 h-3 text-slate-400 shrink-0" />
                  <span className="font-semibold px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 break-all">
                    {item.sample_new || '(empty)'}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </main>
  );
}

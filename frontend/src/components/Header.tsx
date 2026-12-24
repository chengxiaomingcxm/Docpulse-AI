import { shipping } from '../lib/product';
import {
  ArrowLeft,
  BarChart3,
  Briefcase,
  Code2,
  FileText,
  KeyRound,
  Languages,
  Layers,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type { NavTab, RuntimeByokConfig, SystemStatus } from '../types';

interface HeaderProps {
  status: SystemStatus | null;
  byokConfig: RuntimeByokConfig | null;
  wakingUp?: boolean;
  activeNav: NavTab;
  inWorkbench: boolean;
  templateCount: number;
  onSelectNav: (tab: NavTab) => void;
  onBackHome: () => void;
  onRefresh: () => void;
  onOpenByokModal: () => void;
  onOpenApiModal: () => void;
  refreshing?: boolean;
}

export function Header({
  status,
  byokConfig,
  wakingUp = false,
  activeNav,
  inWorkbench,
  templateCount,
  onSelectNav,
  onBackHome,
  onRefresh,
  onOpenByokModal,
  onOpenApiModal,
  refreshing = false,
}: HeaderProps) {
  const { locale, setLocale, t } = useI18n();

  return (
    <header className="sticky top-0 z-30 h-14 bg-white/95 backdrop-blur border-b border-slate-200 px-3 lg:px-5 flex items-center justify-between gap-2 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        {inWorkbench ? (
          <button
            type="button"
            onClick={onBackHome}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition cursor-pointer shrink-0"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            {t('backToList')}
          </button>
        ) : null}

        <button
          type="button"
          onClick={() => {
            onBackHome();
            onSelectNav('workspace');
          }}
          className="flex items-center gap-2.5 text-left cursor-pointer shrink-0"
        >
          <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-600 to-blue-600 text-white flex items-center justify-center shadow-xs shrink-0">
            <Sparkles className="w-4 h-4" />
          </div>
          <div className="flex items-center gap-2">
            <span className="font-semibold text-sm sm:text-base tracking-tight text-slate-900">
              DocPulse AI
            </span>
          </div>
        </button>

        {/* 主导航切换：文档工作台 | 提取模板 */}
        <nav className="hidden md:flex items-center gap-1 ml-2 pl-3 border-l border-slate-200">
          <button
            type="button"
            onClick={() => {
              onBackHome();
              onSelectNav('workspace');
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
              activeNav === 'workspace'
                ? 'bg-indigo-50 text-indigo-700'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            {t('navWorkspace')}
          </button>
          <button
            type="button"
            onClick={() => {
              onBackHome();
              onSelectNav('templates');
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
              activeNav === 'templates'
                ? 'bg-indigo-50 text-indigo-700'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            {t('navTemplates', { count: templateCount })}
          </button>
          {!shipping && <>
          <button
            type="button"
            onClick={() => {
              onBackHome();
              onSelectNav('analytics');
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
              activeNav === 'analytics'
                ? 'bg-indigo-50 text-indigo-700'
                : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
            }`}
          >
            <BarChart3 className="w-3.5 h-3.5" />
            {t('navAnalytics')}
          </button>
          </>}
        </nav>
      </div>

      <div className="flex items-center gap-2 sm:gap-2.5 shrink-0">
        {!status && wakingUp && (
          <div className="hidden xl:flex items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
              <span className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-pulse" />
              {t('serviceWaking')}
            </span>
          </div>
        )}
        {status && (() => {
          const activeProviders = (
            [
              ['openai', 'OpenAI'],
              ['gemini', 'Gemini'],
              ['claude', 'Claude'],
              ['custom', 'Self-Hosted'],
            ] as const
          )
            .filter(([key]) => status.providers[key]?.configured)
            .map(([, label]) => label);

          return (
            <div className="hidden lg:flex items-center gap-2 text-xs">
              <span className="hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500" />
                {t('serviceOnline')}
              </span>
              <button
                type="button"
                onClick={onOpenByokModal}
                title={t('byokTooltip')}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border font-medium transition cursor-pointer ${
                  byokConfig
                    ? 'bg-violet-50 text-violet-700 border-violet-300 hover:bg-violet-100'
                    : activeProviders.length > 0
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-200 hover:bg-indigo-100'
                      : 'bg-slate-50 text-slate-700 border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/50'
                }`}
              >
                <KeyRound className="w-3.5 h-3.5" />
                {byokConfig
                  ? locale === 'zh'
                    ? `会话 BYOK · ${byokConfig.provider.toUpperCase()}`
                    : `Session BYOK · ${byokConfig.provider.toUpperCase()}`
                  : activeProviders.length > 0
                    ? t('byokActiveBadge', { providers: activeProviders.join(' · ') })
                    : locale === 'zh'
                      ? '配置临时 BYOK Key'
                      : 'Set BYOK Key'}
              </button>
            </div>
          );
        })()}

        {/* 移动端快捷切换模板页 */}
        <button
          type="button"
          onClick={() => {
            onBackHome();
            onSelectNav(activeNav === 'templates' ? 'workspace' : 'templates');
          }}
          className="md:hidden inline-flex items-center gap-1 px-2 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-700"
        >
          <Layers className="w-3.5 h-3.5" />
        </button>

        {/* 中英双语一键切换胶囊 */}
        <div
          className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-100/80 p-0.5 text-[11px] font-semibold"
          role="group"
          aria-label="Language switcher"
        >
          <span className="px-1.5 text-slate-400 hidden sm:inline-flex">
            <Languages className="w-3.5 h-3.5" />
          </span>
          <button
            type="button"
            onClick={() => setLocale('zh')}
            className={`px-2 py-1 rounded-md transition cursor-pointer ${
              locale === 'zh'
                ? 'bg-white text-indigo-700 shadow-2xs'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            中文
          </button>
          <button
            type="button"
            onClick={() => setLocale('en')}
            className={`px-2 py-1 rounded-md transition cursor-pointer ${
              locale === 'en'
                ? 'bg-white text-indigo-700 shadow-2xs'
                : 'text-slate-500 hover:text-slate-800'
            }`}
          >
            EN
          </button>
        </div>

        {['127.0.0.1', 'localhost'].includes(window.location.hostname) && (
          <a className="text-xs text-indigo-700 hover:underline" href={shipping ? '?mode=general' : '?'}>
            {shipping ? (locale === 'zh' ? '通用版' : 'General') : (locale === 'zh' ? '提单版' : 'Shipping')}
          </a>
        )}
        {!shipping && <>
        <button
          type="button"
          onClick={onOpenApiModal}
          className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition cursor-pointer"
          title={locale === 'zh' ? 'REST API 与 Webhook 接入代码' : 'REST API & Webhook Integration Code'}
        >
          <Code2 className="w-3.5 h-3.5 text-indigo-600" />
          <span>API</span>
        </button>

        <a
          href="https://www.upwork.com/freelancers/~01e79ad52fe73d607e"
          target="_blank"
          rel="noopener noreferrer"
          className="hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold rounded-lg bg-slate-900 hover:bg-slate-800 text-white transition shadow-2xs"
          title={locale === 'zh' ? '企业定制开发 / ERP 对接 / 私有化部署' : 'Hire for Custom IDP & ERP Integration'}
        >
          <Briefcase className="w-3.5 h-3.5 text-indigo-300" />
          <span>{locale === 'zh' ? '定制对接' : 'Hire Me'}</span>
        </a>

        </>}
        <button
          type="button"
          onClick={onRefresh}
          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 transition cursor-pointer"
          title={t('refreshTooltip')}
        >
          <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? 'animate-spin' : ''}`} />
          <span className="hidden sm:inline">{t('refresh')}</span>
        </button>
      </div>
    </header>
  );
}

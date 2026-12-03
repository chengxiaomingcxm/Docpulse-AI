import { useEffect, useState } from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  Globe,
  Loader2,
  RotateCw,
  Send,
  ShieldCheck,
  Webhook,
  X,
  XCircle,
  Zap,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { api } from '../lib/api';
import type { WebhookLogItem } from '../types';

interface WebhookModalProps {
  documentId: string;
  filename: string;
  onClose: () => void;
  onDelivered?: () => void;
}

const DEFAULT_MOCK_URL = 'mock://erp.enterprise.local/api/v1/documents/ingest';

export function WebhookModal({
  documentId,
  filename,
  onClose,
  onDelivered,
}: WebhookModalProps) {
  const { locale, t } = useI18n();

  const [targetUrl, setTargetUrl] = useState(DEFAULT_MOCK_URL);
  const [signingSecret, setSigningSecret] = useState('whsec_docpulse_demo_signing_key');
  const [previewJson, setPreviewJson] = useState<string>('');
  const [logs, setLogs] = useState<WebhookLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [sendingMode, setSendingMode] = useState<'simulate' | 'live' | null>(null);
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const load = async () => {
      setLoading(true);
      try {
        const [preview, history] = await Promise.all([
          api.getWebhookPreview(documentId),
          api.listWebhookLogs(documentId),
        ]);
        if (!active) return;
        setPreviewJson(JSON.stringify(preview, null, 2));
        setLogs(history);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : 'Load failed');
      } finally {
        if (active) setLoading(false);
      }
    };
    void load();
    return () => {
      active = false;
    };
  }, [documentId]);

  const handlePush = async (simulate: boolean) => {
    setSendingMode(simulate ? 'simulate' : 'live');
    setError(null);
    try {
      const log = await api.pushWebhook(documentId, targetUrl, simulate, signingSecret);
      setLogs((prev) => [log, ...prev]);
      onDelivered?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Push failed');
    } finally {
      setSendingMode(null);
    }
  };

  const handleRetry = async (logId: string) => {
    setRetryingId(logId);
    setError(null);
    try {
      const log = await api.retryWebhook(logId, signingSecret);
      setLogs((prev) => [log, ...prev]);
      onDelivered?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Retry failed');
    } finally {
      setRetryingId(null);
    }
  };

  const handleCopy = async () => {
    if (!previewJson) return;
    await navigator.clipboard.writeText(previewJson);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  const formatTime = (iso: string) => {
    try {
      return new Date(iso).toLocaleString(locale === 'en' ? 'en-US' : 'zh-CN', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[88vh] flex flex-col rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* 头部 */}
        <div className="px-5 py-4 border-b border-slate-200 flex items-start justify-between gap-3 bg-slate-50/80">
          <div className="flex items-start gap-3 min-w-0">
            <div className="w-9 h-9 rounded-xl bg-indigo-600 text-white flex items-center justify-center shrink-0">
              <Webhook className="w-4 h-4" />
            </div>
            <div className="min-w-0">
              <h3 className="text-sm font-semibold text-slate-900">
                {t('webhookModalTitle')}
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">{t('webhookModalSubtitle')}</p>
              <p className="text-[11px] font-mono text-indigo-600 truncate mt-1">
                {filename}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* 内容滚动区 */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-700">
              {error}
            </div>
          )}

          {/* URL 与推送操作 */}
          <div className="space-y-2">
            <label className="block text-xs font-semibold text-slate-700">
              {t('webhookTargetUrl')}
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <div className="relative flex-1">
                <Globe className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={targetUrl}
                  onChange={(e) => setTargetUrl(e.target.value)}
                  placeholder={t('webhookUrlPlaceholder')}
                  className="w-full h-9.5 pl-9 pr-3 rounded-lg border border-slate-300 text-xs font-mono text-slate-800 focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15"
                />
              </div>
              <button
                type="button"
                disabled={Boolean(sendingMode) || !targetUrl.trim()}
                onClick={() => void handlePush(true)}
                className="inline-flex items-center justify-center gap-1.5 h-9.5 px-3.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition cursor-pointer disabled:opacity-50 shrink-0"
              >
                {sendingMode === 'simulate' ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Zap className="w-3.5 h-3.5" />
                )}
                {t('webhookSimulateBtn')}
              </button>
              <button
                type="button"
                disabled={
                  Boolean(sendingMode) ||
                  !targetUrl.trim() ||
                  targetUrl.startsWith('mock://')
                }
                onClick={() => void handlePush(false)}
                className="inline-flex items-center justify-center gap-1.5 h-9.5 px-3.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-700 text-xs font-semibold transition cursor-pointer disabled:opacity-45 shrink-0"
              >
                {sendingMode === 'live' ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Send className="w-3.5 h-3.5" />
                )}
                {t('webhookRealPushBtn')}
              </button>
            </div>

            {/* HMAC-SHA256 Signing Secret */}
            <div className="rounded-xl bg-slate-50 border border-slate-200 px-3 py-2 flex flex-col sm:flex-row sm:items-center gap-2 text-xs">
              <div className="inline-flex items-center gap-1.5 text-emerald-700 font-semibold shrink-0">
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>HMAC-SHA256 Secret</span>
              </div>
              <input
                type="text"
                value={signingSecret}
                onChange={(e) => setSigningSecret(e.target.value)}
                placeholder="whsec_..."
                className="flex-1 h-7.5 px-2.5 rounded-md border border-slate-200 bg-white font-mono text-[11px] text-slate-700 focus:outline-none focus:border-indigo-400"
              />
              <span className="text-[10px] text-slate-500 font-mono shrink-0">
                Header: X-DocPulse-Signature
              </span>
            </div>
          </div>

          {/* JSON Payload 预览 */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">
                {t('webhookPayloadPreview')}
              </span>
              <button
                type="button"
                onClick={() => void handleCopy()}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-md text-[11px] font-medium border border-slate-200 bg-white hover:bg-slate-50 text-slate-600 cursor-pointer"
              >
                {copied ? (
                  <Check className="w-3 h-3 text-emerald-600" />
                ) : (
                  <Copy className="w-3 h-3" />
                )}
                {copied ? t('webhookCopied') : t('webhookCopyJson')}
              </button>
            </div>
            <pre className="rounded-xl bg-slate-900 text-slate-100 p-3.5 text-[11px] font-mono overflow-auto max-h-48 leading-relaxed">
              {loading ? '...' : previewJson}
            </pre>
          </div>

          {/* 推送历史日志 */}
          <div className="space-y-2">
            <h4 className="text-xs font-semibold text-slate-700">
              {t('webhookHistoryTitle', { count: logs.length })}
            </h4>
            {logs.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-4 text-center text-xs text-slate-500">
                {t('webhookNoLogs')}
              </div>
            ) : (
              <div className="space-y-2">
                {logs.map((log) => (
                  <div
                    key={log.id}
                    className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 space-y-1 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        {log.success ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 text-[10px] font-semibold shrink-0">
                            <CheckCircle2 className="w-3 h-3" />
                            {t('webhookSuccess')} ({log.status_code})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200 text-[10px] font-semibold shrink-0">
                            <XCircle className="w-3 h-3" />
                            {t('webhookFailed')} ({log.status_code})
                          </span>
                        )}
                        <span className="font-mono text-[11px] text-slate-600 truncate">
                          {log.target_url}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="text-[10px] text-slate-400 tabular-nums">
                          {formatTime(log.created_at)}
                        </span>
                        <button
                          type="button"
                          disabled={retryingId === log.id || Boolean(sendingMode)}
                          onClick={() => void handleRetry(log.id)}
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md border text-[10px] font-semibold transition cursor-pointer disabled:opacity-50 ${
                            log.success
                              ? 'border-slate-200 bg-white text-slate-600 hover:bg-slate-100'
                              : 'border-rose-300 bg-rose-50 text-rose-700 hover:bg-rose-100'
                          }`}
                        >
                          <RotateCw
                            className={`w-2.5 h-2.5 ${retryingId === log.id ? 'animate-spin' : ''}`}
                          />
                          {locale === 'zh' ? '重试' : 'Retry'}
                        </button>
                      </div>
                    </div>
                    <p className="text-[11px] font-mono text-slate-500 break-all">
                      {log.response_excerpt}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

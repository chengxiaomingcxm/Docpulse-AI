import { useState } from 'react';
import { CheckCircle2, Eye, EyeOff, KeyRound, ShieldCheck, Trash2, X } from 'lucide-react';
import { useI18n } from '../i18n';
import type { ByokProvider, RuntimeByokConfig } from '../types';

interface ByokModalProps {
  current: RuntimeByokConfig | null;
  onSave: (cfg: RuntimeByokConfig | null) => void;
  onClose: () => void;
}

const PROVIDER_DEFAULTS: Record<
  ByokProvider,
  { label: string; modelPlaceholder: string; baseUrlPlaceholder: string; keyPlaceholder: string }
> = {
  openai: {
    label: 'OpenAI Vision (GPT-4o)',
    modelPlaceholder: 'gpt-4o-mini (default)',
    baseUrlPlaceholder: 'https://api.openai.com/v1',
    keyPlaceholder: 'sk-...',
  },
  gemini: {
    label: 'Google Gemini Vision',
    modelPlaceholder: 'gemini-3.5-flash-lite (default)',
    baseUrlPlaceholder: 'Managed by Google SDK',
    keyPlaceholder: 'AIza...',
  },
  claude: {
    label: 'Anthropic Claude Vision',
    modelPlaceholder: 'claude-3-5-sonnet-latest (default)',
    baseUrlPlaceholder: 'https://api.anthropic.com',
    keyPlaceholder: 'sk-ant-...',
  },
  custom: {
    label: 'Self-Hosted / OpenAI-Compatible (Ollama · vLLM · Azure)',
    modelPlaceholder: 'e.g. qwen2.5:14b / deepseek-chat',
    baseUrlPlaceholder: 'https://api.example.com/v1',
    keyPlaceholder: 'API Key (optional for local Ollama)',
  },
};

export function ByokModal({ current, onSave, onClose }: ByokModalProps) {
  const { locale } = useI18n();
  const isZh = locale === 'zh';

  const [provider, setProvider] = useState<ByokProvider>(current?.provider ?? 'openai');
  const [apiKey, setApiKey] = useState(current?.apiKey ?? '');
  const [baseUrl, setBaseUrl] = useState(current?.baseUrl ?? '');
  const [model, setModel] = useState(current?.model ?? '');
  const [showKey, setShowKey] = useState(false);

  const meta = PROVIDER_DEFAULTS[provider];
  const canSave =
    provider === 'custom'
      ? Boolean(baseUrl.trim() && model.trim()) || Boolean(apiKey.trim())
      : Boolean(apiKey.trim());

  const handleSave = () => {
    if (!canSave) return;
    onSave({
      provider,
      apiKey: apiKey.trim(),
      baseUrl: baseUrl.trim(),
      model: model.trim(),
    });
    onClose();
  };

  const handleClear = () => {
    onSave(null);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-xs p-4">
      <div className="w-full max-w-lg rounded-2xl bg-white border border-slate-200 shadow-2xl overflow-hidden">
        <div className="px-5 py-4 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-xl bg-white/15 flex items-center justify-center">
              <KeyRound className="w-4 h-4 text-indigo-200" />
            </div>
            <div>
              <h2 className="text-sm font-bold">
                {isZh ? '前端临时 BYOK 模型密钥配置' : 'Session BYOK API Key Settings'}
              </h2>
              <p className="text-[11px] text-slate-300">
                {isZh
                  ? '上传真实业务单据？填入自己的 Key 即刻体验真实多模态视觉提取'
                  : 'Test with your own real PDFs/images using your own LLM API key'}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10 transition cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {/* 安全隐私声明 */}
          <div className="rounded-xl bg-emerald-50 border border-emerald-200 px-3.5 py-2.5 flex items-start gap-2.5 text-xs text-emerald-800">
            <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
            <p>
              {isZh
                ? '安全承诺：密钥仅保存在当前浏览器标签页（sessionStorage），每次请求通过加密请求头透传，服务端绝不落库、不打印日志，关闭标签页自动销毁。'
                : 'Zero-Storage Guarantee: Your key stays strictly in this browser tab (sessionStorage) and is sent per-request via headers. Never logged or persisted on the server.'}
            </p>
          </div>

          {/* Provider 选择 */}
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-700">
              {isZh ? '选择多模态 / LLM 引擎' : 'Model Provider'}
            </label>
            <div className="grid grid-cols-2 gap-2">
              {(['openai', 'gemini', 'claude', 'custom'] as ByokProvider[]).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setProvider(p)}
                  className={`px-3 py-2 rounded-xl border text-left text-xs font-medium transition cursor-pointer ${
                    provider === p
                      ? 'border-indigo-500 bg-indigo-50 text-indigo-700 ring-1 ring-indigo-500/30'
                      : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
                  }`}
                >
                  <div className="font-semibold capitalize">
                    {p === 'custom' ? (isZh ? '私有化 / 兼容接口' : 'Self-Hosted / Custom') : p}
                  </div>
                  <div className="text-[10px] text-slate-500 truncate mt-0.5">
                    {p === 'openai'
                      ? 'GPT-4o / 4o-mini'
                      : p === 'gemini'
                        ? 'Gemini 2.5 Flash'
                        : p === 'claude'
                          ? 'Claude 3.5 Sonnet'
                          : 'Ollama · vLLM · Azure'}
                  </div>
                </button>
              ))}
            </div>
          </div>

          {/* API Key 输入 */}
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-slate-700">
              API Key {provider === 'custom' ? (isZh ? '（可选）' : '(Optional)') : '*'}
            </label>
            <div className="relative">
              <input
                type={showKey ? 'text' : 'password'}
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={meta.keyPlaceholder}
                autoComplete="off"
                className="w-full h-9 pl-3 pr-9 rounded-lg border border-slate-300 text-xs font-mono focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
              <button
                type="button"
                onClick={() => setShowKey((s) => !s)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                {showKey ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>

          {/* 可选 Model & Base URL */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1">
              <label className="text-xs font-medium text-slate-600">
                {isZh ? '模型名称（选填）' : 'Model Override (Optional)'}
              </label>
              <input
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder={meta.modelPlaceholder}
                className="w-full h-9 px-3 rounded-lg border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
              />
            </div>

            {provider !== 'gemini' && (
              <div className="space-y-1">
                <label className="text-xs font-medium text-slate-600">
                  {isZh ? '自定义 Base URL（选填）' : 'Base URL (Optional)'}
                </label>
                <input
                  type="text"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder={meta.baseUrlPlaceholder}
                  className="w-full h-9 px-3 rounded-lg border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-indigo-500"
                />
              </div>
            )}
          </div>
        </div>

        <div className="px-5 py-3.5 bg-slate-50 border-t border-slate-200 flex items-center justify-between gap-2">
          {current ? (
            <button
              type="button"
              onClick={handleClear}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-rose-600 hover:bg-rose-50 transition cursor-pointer"
            >
              <Trash2 className="w-3.5 h-3.5" />
              {isZh ? '清除临时密钥' : 'Clear Key'}
            </button>
          ) : (
            <span className="text-[11px] text-slate-400">
              {isZh ? '未配置时自动使用内置演示模式' : 'Falls back to Built-in Demo Mode if unset'}
            </span>
          )}

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-1.5 rounded-lg border border-slate-200 bg-white text-xs font-medium text-slate-600 hover:bg-slate-50 transition cursor-pointer"
            >
              {isZh ? '取消' : 'Cancel'}
            </button>
            <button
              type="button"
              onClick={handleSave}
              disabled={!canSave}
              className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-semibold hover:bg-indigo-700 disabled:opacity-45 transition cursor-pointer"
            >
              <CheckCircle2 className="w-3.5 h-3.5" />
              {isZh ? '启用会话 BYOK' : 'Apply Session Key'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

import { useMemo, useState } from 'react';
import { Check, Code2, Copy, ShieldCheck, Terminal, X } from 'lucide-react';
import { useI18n } from '../i18n';
import type { Template } from '../types';

interface ApiIntegrationModalProps {
  templates: Template[];
  onClose: () => void;
}

type CodeLang = 'curl' | 'python' | 'node' | 'webhook_verify';

export function ApiIntegrationModal({ templates, onClose }: ApiIntegrationModalProps) {
  const { locale, localizeTemplateName } = useI18n();
  const isZh = locale === 'zh';

  const [selectedTpl, setSelectedTpl] = useState<string>('auto');
  const [codeLang, setCodeLang] = useState<CodeLang>('curl');
  const [copied, setCopied] = useState(false);

  const origin =
    typeof window !== 'undefined' && window.location.origin
      ? window.location.origin
      : 'https://docpulse-ai-production.up.railway.app';

  const codeSnippet = useMemo(() => {
    if (codeLang === 'curl') {
      return `# 1) Upload & auto-extract document (supports Auto-Classify & session BYOK headers)
curl -X POST "${origin}/api/documents/upload" \\
  -H "X-BYOK-Provider: openai" \\
  -H "X-BYOK-Api-Key: $OPENAI_API_KEY" \\
  -F "file=@./invoice.pdf" \\
  -F "template_id=${selectedTpl}" \\
  -F "provider=auto"

# 2) Or trigger async background job & poll step progress
curl -X POST "${origin}/api/documents/upload-async" \\
  -F "file=@./invoice.pdf" \\
  -F "template_id=${selectedTpl}"`;
    }

    if (codeLang === 'python') {
      return `import os, requests

API_BASE = "${origin}"
headers = {
    # Optional: pass your own LLM key per-request (zero server storage)
    "X-BYOK-Provider": "openai",
    "X-BYOK-Api-Key": os.environ.get("OPENAI_API_KEY", ""),
}

with open("invoice.pdf", "rb") as fp:
    resp = requests.post(
        f"{API_BASE}/api/documents/upload",
        headers=headers,
        files={"file": ("invoice.pdf", fp, "application/pdf")},
        data={"template_id": "${selectedTpl}", "provider": "auto"},
        timeout=60,
    )
resp.raise_for_status()
doc = resp.json()
print("Routed template:", doc["template_id"], "| Auto:", doc["auto_classified"])
print("Validation alerts:", [v for v in doc["validation_results"] if not v["passed"]])`;
    }

    if (codeLang === 'node') {
      return `import fs from 'node:fs';

const form = new FormData();
form.append('file', new Blob([fs.readFileSync('invoice.pdf')]), 'invoice.pdf');
form.append('template_id', '${selectedTpl}');
form.append('provider', 'auto');

const res = await fetch('${origin}/api/documents/upload', {
  method: 'POST',
  headers: {
    'X-BYOK-Provider': 'openai',
    'X-BYOK-Api-Key': process.env.OPENAI_API_KEY ?? '',
  },
  body: form,
});
const doc = await res.json();
console.log('Extracted fields:', doc.extraction.reviewed_fields);`;
    }

    return `# Verify DocPulse AI HMAC-SHA256 Webhook signature (Python / FastAPI example)
import hashlib, hmac

def verify_docpulse_signature(raw_body: bytes, sig_header: str, secret: str) -> bool:
    # Header format: X-DocPulse-Signature: t=<unix_ts>,v1=<hex_digest>
    parts = dict(item.split("=", 1) for item in sig_header.split(",") if "=" in item)
    ts, v1 = parts.get("t", ""), parts.get("v1", "")
    expected = hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, v1)`;
  }, [codeLang, origin, selectedTpl]);

  const handleCopy = async () => {
    await navigator.clipboard.writeText(codeSnippet);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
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
        <div className="px-5 py-4 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white flex items-center justify-between gap-3">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-xl bg-white/15 flex items-center justify-center shrink-0">
              <Code2 className="w-4 h-4 text-indigo-200" />
            </div>
            <div className="min-w-0">
              <h2 className="text-sm font-bold">
                {isZh ? '开发者 REST API 与自动化集成' : 'Developer REST API & Automation Integration'}
              </h2>
              <p className="text-[11px] text-slate-300 truncate">
                {isZh
                  ? '一键接入 ERP / n8n / Make / Zapier，支持同步、异步任务与 Webhook HMAC 验签'
                  : 'Connect directly to ERP, n8n, Make, or Zapier with sync/async APIs & signed Webhooks'}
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

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {/* 模板选择 + 语言 Tab */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs font-medium flex-wrap">
              {(
                [
                  ['curl', 'cURL'],
                  ['python', 'Python'],
                  ['node', 'Node.js'],
                  ['webhook_verify', isZh ? 'Webhook 验签' : 'Verify Webhook'],
                ] as [CodeLang, string][]
              ).map(([k, label]) => (
                <button
                  key={k}
                  type="button"
                  onClick={() => setCodeLang(k)}
                  className={`px-2.5 py-1.5 rounded-md transition cursor-pointer ${
                    codeLang === k
                      ? 'bg-white text-indigo-700 shadow-2xs font-semibold'
                      : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            {codeLang !== 'webhook_verify' && (
              <select
                value={selectedTpl}
                onChange={(e) => setSelectedTpl(e.target.value)}
                className="h-8 px-2.5 rounded-lg border border-slate-200 bg-white text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 cursor-pointer"
              >
                <option value="auto">
                  {isZh ? '✨ Auto-Classify (自动识别路由)' : '✨ Auto-Classify (Auto Route)'}
                </option>
                {templates.map((tpl) => (
                  <option key={tpl.id} value={tpl.id}>
                    {localizeTemplateName(tpl.id, tpl.name)} ({tpl.id})
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* 代码块 */}
          <div className="relative rounded-xl bg-slate-950 border border-slate-800 overflow-hidden">
            <div className="px-3.5 py-2 bg-slate-900 border-b border-slate-800 flex items-center justify-between text-[11px] text-slate-400">
              <span className="inline-flex items-center gap-1.5 font-mono">
                <Terminal className="w-3.5 h-3.5 text-indigo-400" />
                {codeLang === 'webhook_verify'
                  ? 'X-DocPulse-Signature (HMAC-SHA256)'
                  : `POST /api/documents/upload · template_id=${selectedTpl}`}
              </span>
              <button
                type="button"
                onClick={() => void handleCopy()}
                className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white/10 hover:bg-white/20 text-slate-200 transition cursor-pointer"
              >
                {copied ? (
                  <Check className="w-3 h-3 text-emerald-400" />
                ) : (
                  <Copy className="w-3 h-3" />
                )}
                {copied ? (isZh ? '已复制' : 'Copied') : isZh ? '复制代码' : 'Copy'}
              </button>
            </div>
            <pre className="p-4 text-[11.5px] font-mono text-slate-100 overflow-x-auto leading-relaxed">
              {codeSnippet}
            </pre>
          </div>

          {/* 生产集成亮点说明 */}
          <div className="rounded-xl bg-indigo-50/70 border border-indigo-200/80 px-3.5 py-3 flex items-start gap-2.5 text-xs text-indigo-900">
            <ShieldCheck className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
            <div className="space-y-1">
              <div className="font-semibold">
                {isZh ? '开箱即用的生产级集成规范' : 'Production-Ready Integration Specs'}
              </div>
              <p className="text-[11px] text-indigo-800/90 leading-relaxed">
                {isZh
                  ? '完整 OpenAPI / Swagger 交互式文档位于 /docs。Webhook 推送默认附带 X-DocPulse-Timestamp 与 X-DocPulse-Signature (HMAC-SHA256) 签名头并支持失败一键重试，可直接对接 n8n、Make、Zapier 或企业 ERP。'
                  : 'Interactive OpenAPI / Swagger docs are available at /docs. Every Webhook push includes X-DocPulse-Timestamp & X-DocPulse-Signature (HMAC-SHA256) headers with 1-click retry for ERP, n8n, Make, or Zapier.'}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

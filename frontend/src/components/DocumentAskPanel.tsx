import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Check,
  ClipboardPlus,
  Crosshair,
  Loader2,
  MessageSquareText,
  Send,
  ShieldCheck,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { api } from '../lib/api';
import type {
  DocumentDetail,
  QACitationItem,
  QAHistoryMessage,
  SelectableProvider,
} from '../types';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  grounded?: boolean;
  citations?: QACitationItem[];
  followups?: string[];
  provider?: string;
  modelName?: string;
  processingMs?: number;
  error?: boolean;
}

interface DocumentAskPanelProps {
  document: DocumentDetail;
  provider: SelectableProvider;
  activeCitation: QACitationItem | null;
  onFocusCitation: (citation: QACitationItem) => void;
  onAppendReviewerNote: (noteSnippet: string) => void;
}

/** 轻量渲染加粗 (**text**) 与行内代码 (`code`)，避免引入额外 Markdown 依赖。 */
function renderInlineFormatted(line: string) {
  const tokens = line.split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return tokens.map((tok, i) => {
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return (
        <strong key={i} className="font-semibold text-slate-900">
          {tok.slice(2, -2)}
        </strong>
      );
    }
    if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) {
      return (
        <code
          key={i}
          className="px-1 py-0.5 rounded bg-slate-100 text-indigo-700 font-mono text-[11px]"
        >
          {tok.slice(1, -1)}
        </code>
      );
    }
    return <span key={i}>{tok}</span>;
  });
}

function getStarterQuestions(doc: DocumentDetail, locale: 'zh' | 'en'): string[] {
  const cat = (doc.template?.category || '').toLowerCase();
  const tplId = (doc.template_id || '').toLowerCase();
  const fname = (doc.filename || '').toLowerCase();

  const isInvoice =
    cat === 'finance' || tplId.includes('invoice') || fname.includes('inv');
  const isContract =
    cat === 'legal' || tplId.includes('contract') || fname.includes('msa');
  const isResume =
    cat === 'hr' || tplId.includes('resume') || fname.includes('resume');

  if (locale === 'zh') {
    if (isInvoice) {
      return [
        '这张发票的税率是多少？税额有没有识别误差？',
        '银行汇款账号和付款账期是什么？',
        '总结买方、卖方和采购服务明细。',
      ];
    }
    if (isContract) {
      return [
        '违约金上限和争议管辖法律是什么？',
        '总结付款里程碑和最终交付截止日期。',
        '知识产权归属与保密期限怎么约定？',
      ];
    }
    if (isResume) {
      return [
        '总结核心技术栈和量化 AI 项目成果。',
        '候选人的学历背景和期望薪资范围是多少？',
      ];
    }
    return [
      '总结这份文档的核心信息与关键金额/日期。',
      '文档中有哪些需要注意的风险或待复核字段？',
    ];
  }

  if (isInvoice) {
    return [
      'Is there any tax calculation discrepancy?',
      'What are the wire payment instructions & terms?',
      'Summarize the buyer, vendor, and line item.',
    ];
  }
  if (isContract) {
    return [
      'What is the liquidated damages cap & governing law?',
      'Summarize payment milestones & delivery deadline.',
      'Who owns the IP and what is the confidentiality term?',
    ];
  }
  if (isResume) {
    return [
      'Summarize core AI stack & measurable impact.',
      'What is the candidate’s education & salary expectation?',
    ];
  }
  return [
    'Summarize the key entities, amounts, and dates in this document.',
    'Are there any anomalies or clauses requiring human review?',
  ];
}

export function DocumentAskPanel(props: DocumentAskPanelProps) {
  return <DocumentChat key={props.document.id} {...props} />;
}

function DocumentChat({
  document,
  provider,
  activeCitation,
  onFocusCitation,
  onAppendReviewerNote,
}: DocumentAskPanelProps) {
  const { locale, t } = useI18n();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [asking, setAsking] = useState(false);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);

  const listEndRef = useRef<HTMLDivElement | null>(null);

  const pending = useRef<AbortController | null>(null);
  useLayoutEffect(() => () => pending.current?.abort(), []);

  const clearChat = () => {
    pending.current?.abort();
    pending.current = null;
    setAsking(false);
    setMessages([]);
    setCopiedMsgId(null);
  };

  useEffect(() => {
    listEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, asking]);

  const starterQuestions = useMemo(
    () => getStarterQuestions(document, locale),
    [document, locale]
  );

  const handleSend = async (rawQuestion?: string) => {
    const q = (rawQuestion ?? input).trim();
    if (!q || pending.current) return;
    const controller = new AbortController();
    pending.current = controller;

    const userMsg: ChatMessage = {
      id: `u_${Date.now()}`,
      role: 'user',
      content: q,
    };

    const historyPayload: QAHistoryMessage[] = messages
      .filter((m) => !m.error)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }));

    setMessages((prev) => [...prev, userMsg]);
    if (!rawQuestion) setInput('');
    setAsking(true);

    try {
      const res = await api.askDocument(document.id, {
        question: q,
        history: historyPayload,
        provider,
        lang: locale,
      }, controller.signal);
      if (controller.signal.aborted) return;

      const assistantMsg: ChatMessage = {
        id: `a_${Date.now()}`,
        role: 'assistant',
        content: res.answer,
        grounded: res.grounded,
        citations: res.citations,
        followups: res.suggested_followups,
        provider: res.provider,
        modelName: res.model_name,
        processingMs: res.processing_ms,
      };
      setMessages((prev) => [...prev, assistantMsg]);

      // 自动高亮第一条带精确坐标的视觉溯源引用，带来“问完即跳框”的震撼体验
      const firstGrounded = res.citations.find((c) => c.bbox !== null) ?? res.citations[0];
      if (firstGrounded) {
        onFocusCitation(firstGrounded);
      }
    } catch (err) {
      if (controller.signal.aborted) return;
      const errText = err instanceof Error ? err.message : t('askAiErrorFallback');
      setMessages((prev) => [
        ...prev,
        {
          id: `e_${Date.now()}`,
          role: 'assistant',
          content: errText,
          grounded: false,
          error: true,
        },
      ]);
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        setAsking(false);
      }
    }
  };

  const handleAddNote = (msg: ChatMessage) => {
    const clean = msg.content.replace(/\*\*/g, '').replace(/\n+/g, ' ').trim();
    const prefix = locale === 'zh' ? '[AI 核查] ' : '[AI Q&A] ';
    onAppendReviewerNote(`${prefix}${clean.slice(0, 320)}`);
    setCopiedMsgId(msg.id);
    window.setTimeout(() => {
      setCopiedMsgId((cur) => (cur === msg.id ? null : cur));
    }, 2200);
  };

  return (
    <div className="flex-1 flex flex-col min-h-0 bg-slate-50">
      {/* 顶部小提示条：强调严格防幻觉与视觉溯源 */}
      <div className="px-3.5 py-2 bg-gradient-to-r from-cyan-50/90 via-indigo-50/60 to-white border-b border-slate-200/80 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-1.5 text-[11px] text-slate-700 min-w-0">
          <ShieldCheck className="w-3.5 h-3.5 text-cyan-600 shrink-0" />
          <span className="truncate font-medium">{t('askAiGroundedBanner')}</span>
        </div>
        {messages.length > 0 && (
          <button
            type="button"
            onClick={clearChat}
            className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-800 transition cursor-pointer shrink-0"
            title={t('askAiClearChat')}
          >
            <Trash2 className="w-3 h-3" />
            {t('askAiClearChat')}
          </button>
        )}
      </div>

      {/* 对话消息流 */}
      <div className="flex-1 overflow-y-auto p-3.5 space-y-3.5">
        {messages.length === 0 ? (
          <div className="rounded-xl bg-white border border-slate-200 p-4 space-y-3.5 shadow-2xs">
            <div className="flex items-start gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-cyan-500 to-indigo-600 text-white flex items-center justify-center shrink-0 shadow-xs">
                <MessageSquareText className="w-4 h-4" />
              </div>
              <div className="space-y-1">
                <div className="text-xs font-semibold text-slate-900">
                  {t('askAiWelcomeTitle')}
                </div>
                <p className="text-[11px] text-slate-500 leading-relaxed">
                  {t('askAiWelcomeSubtitle')}
                </p>
              </div>
            </div>

            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold text-slate-600 flex items-center gap-1">
                <Sparkles className="w-3 h-3 text-cyan-600" />
                {t('askAiSuggestedLabel')}
              </div>
              <div className="flex flex-col gap-1.5">
                {starterQuestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    disabled={asking}
                    onClick={() => void handleSend(q)}
                    className="text-left px-3 py-2 rounded-lg border border-slate-200 bg-slate-50/70 hover:bg-cyan-50/70 hover:border-cyan-300 text-xs text-slate-700 hover:text-cyan-900 transition cursor-pointer disabled:opacity-50"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          messages.map((msg, idx) => {
            const isUser = msg.role === 'user';
            const isLastAssistant = !isUser && idx === messages.length - 1;

            if (isUser) {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-tr-xs bg-indigo-600 text-white px-3.5 py-2 text-xs leading-relaxed shadow-2xs">
                    {msg.content}
                  </div>
                </div>
              );
            }

            return (
              <div key={msg.id} className="flex items-start gap-2">
                <div className="w-7 h-7 rounded-lg bg-slate-900 text-cyan-300 flex items-center justify-center shrink-0 mt-0.5 shadow-2xs">
                  <Bot className="w-3.5 h-3.5" />
                </div>

                <div className="flex-1 min-w-0 space-y-2">
                  <div
                    className={`rounded-2xl rounded-tl-xs border p-3.5 space-y-2.5 shadow-2xs ${
                      msg.error
                        ? 'bg-rose-50 border-rose-200 text-rose-800'
                        : 'bg-white border-slate-200 text-slate-800'
                    }`}
                  >
                    {/* 顶部 Grounded / Abstention 状态徽章 */}
                    {!msg.error && (
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        {msg.grounded ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                            <ShieldCheck className="w-3 h-3" />
                            {t('askAiGroundedTag', {
                              count: msg.citations?.length ?? 0,
                            })}
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-50 text-amber-800 border border-amber-200">
                            <AlertTriangle className="w-3 h-3" />
                            {t('askAiNotFoundTag')}
                          </span>
                        )}

                        {msg.provider && (
                          <span className="text-[10px] text-slate-400 font-mono">
                            {msg.provider}
                            {msg.processingMs ? ` · ${msg.processingMs}ms` : ''}
                          </span>
                        )}
                      </div>
                    )}

                    {/* 正文回答（支持多行与加粗） */}
                    <div className="text-xs leading-relaxed space-y-1.5 whitespace-pre-line">
                      {msg.content.split('\n').map((line, i) => (
                        <div key={i}>{renderInlineFormatted(line)}</div>
                      ))}
                    </div>

                    {/* 可点击视觉溯源胶囊 */}
                    {msg.citations && msg.citations.length > 0 && (
                      <div className="pt-2 border-t border-slate-100 space-y-1.5">
                        <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                          {t('askAiCitationsTitle')}
                        </div>
                        <div className="flex flex-col gap-1.5">
                          {msg.citations.map((cite) => {
                            const isSelected =
                              activeCitation?.quote === cite.quote &&
                              activeCitation?.page === cite.page;
                            return (
                              <button
                                key={`${msg.id}_c_${cite.index}`}
                                type="button"
                                onClick={() => onFocusCitation(cite)}
                                className={`group w-full text-left px-2.5 py-1.5 rounded-lg border text-[11px] transition flex items-start gap-2 cursor-pointer ${
                                  isSelected
                                    ? 'bg-cyan-50 border-cyan-400 text-cyan-950 ring-2 ring-cyan-400/25'
                                    : 'bg-slate-50/80 border-slate-200 text-slate-700 hover:bg-cyan-50/60 hover:border-cyan-300'
                                }`}
                              >
                                <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-cyan-600 text-white font-semibold text-[10px] shrink-0 mt-0.5">
                                  [{cite.index}] P{cite.page}
                                </span>
                                <span className="flex-1 min-w-0">
                                  <span className="font-semibold text-slate-800 mr-1.5">
                                    {cite.label}
                                  </span>
                                  <span className="text-slate-500 line-clamp-1 italic">
                                    “{cite.quote}”
                                  </span>
                                </span>
                                <Crosshair className="w-3.5 h-3.5 text-cyan-600 shrink-0 mt-0.5 opacity-70 group-hover:opacity-100" />
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    )}

                    {/* 闭环动作：一键写入审核备注 */}
                    {!msg.error && msg.grounded && (
                      <div className="pt-1 flex items-center justify-end">
                        <button
                          type="button"
                          onClick={() => handleAddNote(msg)}
                          className={`inline-flex items-center gap-1 px-2 py-1 rounded-md text-[10px] font-medium border transition cursor-pointer ${
                            copiedMsgId === msg.id
                              ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                              : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50 hover:text-indigo-700'
                          }`}
                        >
                          {copiedMsgId === msg.id ? (
                            <>
                              <Check className="w-3 h-3" />
                              {t('askAiAddedToNotes')}
                            </>
                          ) : (
                            <>
                              <ClipboardPlus className="w-3 h-3" />
                              {t('askAiAddToNotes')}
                            </>
                          )}
                        </button>
                      </div>
                    )}
                  </div>

                  {/* 智能追问芯片（仅显示在最新一条回答下） */}
                  {isLastAssistant && msg.followups && msg.followups.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 pl-0.5">
                      {msg.followups.map((fq) => (
                        <button
                          key={fq}
                          type="button"
                          disabled={asking}
                          onClick={() => void handleSend(fq)}
                          className="px-2.5 py-1 rounded-full border border-slate-200 bg-white hover:bg-cyan-50 hover:border-cyan-300 text-[11px] text-slate-600 hover:text-cyan-900 transition cursor-pointer disabled:opacity-50"
                        >
                          {fq}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            );
          })
        )}

        {asking && (
          <div className="flex items-center gap-2 text-xs text-slate-500 pl-1">
            <Loader2 className="w-3.5 h-3.5 animate-spin text-cyan-600" />
            <span>{t('askAiThinking')}</span>
          </div>
        )}

        <div ref={listEndRef} />
      </div>

      {/* 底部提问输入框 */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void handleSend();
        }}
        className="p-3 bg-white border-t border-slate-200 shrink-0"
      >
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={asking}
            placeholder={t('askAiInputPlaceholder')}
            className="flex-1 h-9 px-3 rounded-lg border border-slate-300 bg-slate-50/50 focus:bg-white text-xs text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-cyan-500 focus:ring-2 focus:ring-cyan-500/20 disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={asking || !input.trim()}
            className="inline-flex items-center justify-center gap-1.5 h-9 px-3.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold transition cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed shrink-0"
          >
            {asking ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Send className="w-3.5 h-3.5" />
            )}
            {t('askAiSend')}
          </button>
        </div>
      </form>
    </div>
  );
}

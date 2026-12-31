import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';

export type Locale = 'zh' | 'en';

const STORAGE_KEY = 'docpulse_locale';

const MESSAGES: Record<Locale, Record<string, string>> = {
  zh: {
    pageTitle: 'DocPulse AI — 智能文档提取与人工校对工作台',
    brandBadge: 'IDP 校对工作台',
    backToList: '返回列表',
    serviceOnline: '服务在线',
    serviceWaking: '服务唤醒中...',
    wakingBannerTitle: '演示服务正在从冷启动休眠唤醒中（通常 5–10 秒），就绪后将自动载入商业样本...',
    wakingBannerAttempt: '自动重连中 ({attempt}/{max})',
    loadingTemplates: '正在加载提取模板...',
    retryNow: '立即重试',
    configuredShort: '已连',
    unconfiguredShort: '未配Key',
    byokReadyBadge: 'Model-Agnostic · BYOK 就绪',
    byokActiveBadge: 'BYOK 已激活: {providers}',
    byokTooltip: '支持自带 Key (BYOK)：OpenAI、Gemini、Claude 或私有化部署 (Ollama / vLLM / Azure / OpenAI 兼容接口)',
    refresh: '刷新',
    refreshTooltip: '刷新状态与列表',

    heroBadge: '模型无关 BYOK · 多模态提取 · 原文坐标高亮 · 人机协同校对',
    heroTitle: '上传非标单据，3 秒完成结构化提取与原文定位',
    heroSubtitle:
      '支持 PDF / 图片发票、合同、简历及自定义表单；低置信度字段自动预警，点击字段即可精准定位原文并完成人工复核。',
    extractTemplate: '提取模板',
    aiEngine: 'AI 提取引擎',
    fieldsUnit: '{count}字段',
    providerAuto: '自动路由（优先已配Key，否则演示）',
    providerOpenai: 'OpenAI Vision (GPT-4o)',
    providerGemini: 'Google Gemini Vision + BBox',
    providerClaude: 'Anthropic Claude Vision',
    providerCustom: '私有化 / OpenAI 兼容 (Ollama · vLLM · Azure)',
    providerDemo: '内置演示引擎（免Key零延迟）',
    providerAutoShort: '自动路由',
    providerOpenaiShort: 'OpenAI Vision',
    providerGeminiShort: 'Gemini Vision',
    providerClaudeShort: 'Claude Vision',
    providerCustomShort: '私有化 / 兼容接口',
    providerDemoShort: '内置演示引擎',
    noKeyTag: '(未配Key)',

    dropTitle: '拖拽 PDF / 图片单据到此处，或点击选择文件上传',
    dropSubtitle: '支持 PDF（多页）、PNG、JPG、WEBP，单文件最大 20MB',
    chooseLocalFile: '选择本地文档',
    cameraCapture: '拍照 / 相册采集',
    processingHint: '正在执行高清渲染、结构化抽取与原文 BBox 坐标对齐...',

    demoSectionTitle: '一键体验内置商业样本（无需准备测试文件）',
    demoSectionSubtitle:
      '点击任意卡片自动生成高仿真中文单据并进入左右分屏校对工作台（当前引擎：{provider}，未配 Key 时自动走演示模式）',
    demoCardAction: '立即体验定位与校对',

    recentTasksTitle: '最近提取任务 ({count})',
    recentTasksEmpty:
      '还没有处理记录，点击上方任意「商业样本卡片」或拖拽上传一份文件即可开始体验！',
    colDocName: '文档名称',
    colTemplate: '模板',
    colEngineLatency: '引擎 / 耗时',
    colReviewHint: '复核提示',
    colStatus: '状态',
    colTime: '时间',
    colAction: '操作',
    pagesUnit: '{count}页',
    lowConfHint: '{count} 项需重点复核',
    allHighConf: '全部高置信度',
    openWorkbench: '打开校对',
    deleteDoc: '删除记录',

    statusReviewing: '待人工校对',
    statusApproved: '已审核入库',
    statusRejected: '已驳回',
    statusProcessing: '解析中',
    statusFailed: '提取失败',

    metaEngine: '引擎：{provider} ({model})',
    metaLatency: '耗时：{ms}ms',
    metaGrounded: '坐标定位：{located}/{total} 项',
    reExtract: '重新提取',
    tabCanvas: '原件画布 ({count}页)',
    tabForm: '结构化字段 ({count})',

    prevPage: '上一页',
    nextPage: '下一页',
    pageIndicator: '第 {current} / {total} 页',
    pageBoxesCount: '本页定位 {count} 处原文框',
    allBoxes: '全部框',
    activeBoxOnly: '仅选中',
    toggleBoxesTooltip: '切换显示全部定位框或仅显示当前选中框',
    zoomOut: '缩小',
    zoomIn: '放大',
    fitWidth: '适应画布宽度',
    noPreviewPage: '暂无可预览的文档页面',
    legendHighConf: '高置信度定位',
    legendLowConf: '低置信度预警 (<80%)',
    canvasBottomTip: '点击任意高亮框可直接定位右侧表单字段',
    boxTooltip: '{label}（置信度 {percent}%）',

    extractedFieldsTitle: '提取字段 ({count})',
    lowConfBadge: '{count} 项低置信度',
    allClearBadge: '全部清晰',
    showAllFields: '显示全部字段',
    onlyLowConfFields: '仅看低置信度',
    needsReviewPrefix: '需复核 ',
    locatedPageTooltip: '点击定位至第 {page} 页原文位置',
    unlocatedTooltip: '未匹配到原文坐标框',
    inputPlaceholder: '请输入 {label}',
    ruleHint: '规则提示：{desc}',
    noFilteredFields: '当前筛选条件下没有需要处理的字段',
    workbenchFooterLeft: '点击字段自动跨页定位左侧原文',
    workbenchFooterRight: 'Phase 3 将接入人工 Diff 对比与审核入库',

    busyUploading: '正在解析并提取「{name}」...',
    busyLoadingDemo: '正在加载商业样本并定位原文坐标...',
    busyOpening: '正在打开校对工作台...',
    errBackendOffline: '无法连接后端服务，请确认 FastAPI 已在 8000 端口启动',
    errUploadFailed: '文件解析提取失败',
    errLoadDemoFailed: '加载演示样本失败',
    errOpenFailed: '打开文档失败',
    errDeleteFailed: '删除文档失败',
    errReExtractFailed: '重新提取失败',
    errReviewFailed: '提交审核操作失败',
    errResetFailed: '还原 AI 原始值失败',

    // Phase 3: 人工 Diff 校对与审核闭环
    legendReviewed: '已确认',
    legendEdited: '已修订',
    legendAiSource: 'AI 溯源',
    citationBoxPrefix: 'AI 溯源 [{index}]',
    tabFieldsReview: '字段校对 ({count})',
    tabDiffAudit: 'Diff 审计 ({count})',
    tabAskAi: 'Ask AI',
    askAiGroundedBanner: '严格基于当前文档作答 · 点击引用胶囊自动跨页高亮原文',
    askAiClearChat: '清空',
    askAiWelcomeTitle: '带视觉溯源的文档 AI 助手',
    askAiWelcomeSubtitle: '用自然语言追问税率差异、违约条款、付款条件或候选人背景。每条结论均附带可点击的 PDF 坐标定位；文档未提及内容将严格拒答，杜绝幻觉。',
    askAiSuggestedLabel: '一键快捷提问',
    askAiGroundedTag: '有据可依 · {count} 处原文溯源',
    askAiNotFoundTag: '文档未提及（防幻觉拒答）',
    askAiCitationsTitle: '点击溯源胶囊在左侧原文高亮定位',
    askAiAddToNotes: '加入审核备注',
    askAiAddedToNotes: '已写入审核备注',
    askAiThinking: '正在检索文档原文并计算 BBox 溯源坐标...',
    askAiInputPlaceholder: '向这份文档提问（如：税率是多少？违约金条款是什么？）...',
    askAiSend: '发送',
    askAiErrorFallback: '文档问答请求失败，请检查所选引擎配置',
    nextFlaggedBtn: '下一待复核',
    nextFlaggedTooltip: '跳转到下一个低置信度或未确认字段 (快捷键 Alt+↓)',
    editedBadge: '已修订',
    confirmedBadge: '已确认',
    markConfirmTooltip: '标记此字段已复核确认 (输入框内按 Ctrl+Enter)',
    revertFieldTooltip: '还原为 AI 原始提取值',
    revertShort: '还原',
    aiOriginalLabel: 'AI 原值',
    humanFixedLabel: '人工修正',
    emptyValuePlaceholder: '(空)',

    metricAiAccuracy: '人工一致率（未修改率）',
    metricEditedCount: '人工修订字段',
    metricReviewProgress: '复核确认进度',
    diffEmptyTitle: '暂无人工修改记录',
    diffEmptySubtitle: '在「字段校对」中修改任意提取值后，此处将实时生成前后对比审计清单',
    clickToLocateOriginal: '定位原文',
    reviewerNoteLabel: '审核备注 / 异常说明',
    reviewerNotePlaceholder: '可记录复核依据、税额差异说明或驳回原因...',
    resetAllToAi: '全部重置为 AI 原值',

    saveDraft: '保存草稿',
    rejectDoc: '驳回',
    approveDoc: '审核通过入库',
    reopenDoc: '解锁重新编辑',
    unsavedChanges: '有未保存的修改',
    allSaved: '已同步至数据库',
    bannerApproved: '该文档已于 {time} 审核通过并锁定入库（人工一致率 {acc}%，人工修订 {edited} 处）',
    bannerRejected: '该文档已被驳回，可点击右侧按钮重新解锁修改或切换引擎重提',
    shortcutHint: '快捷键：Alt+↓ 下一待复核 · Ctrl+Enter 确认并跳转 · Ctrl+S 保存',
    toastDraftSaved: '校对草稿与 Diff 记录已保存',
    toastApproved: '审核通过！最终结构化数据与 Diff 审计已入库',
    toastRejected: '已标记为驳回状态',
    toastReopened: '已解锁为待校对状态',
    toastResetDone: '已全部还原为 AI 原始提取值',

    // Phase 4: 模板管理、批量队列、导出与 Webhook 集成
    navWorkspace: '文档工作台',
    navTemplates: '提取模板 ({count})',
    dropMultiHint: '支持一次拖拽或选择多份 PDF / 图片批量处理，单文件最大 20MB',
    batchQueueTitle: '批量上传解析队列 ({done}/{total})',
    batchStatusQueued: '排队中',
    batchStatusUploading: '解析提取中...',
    batchStatusDone: '已完成',
    batchStatusError: '失败',
    batchClearDone: '清空进度',
    batchOpenItem: '进入校对',

    selectedCountLabel: '已勾选 {count} 份文档',
    exportExcel: '导出 Excel (.xlsx)',
    exportCsv: '导出 CSV',
    exportJson: '导出 JSON',
    exportBtn: '导出数据',
    webhookBtn: 'Webhook 推送',
    toastExportDone: '导出文件已生成并开始下载',
    errExportFailed: '导出数据失败',

    // Webhook 推送弹窗
    webhookModalTitle: '企业系统 Webhook 推送集成',
    webhookModalSubtitle: '将校对后的标准结构化 JSON 与 Diff 审计实时推送到 ERP / CRM / 飞书多维表格',
    webhookTargetUrl: '目标 Webhook URL',
    webhookUrlPlaceholder: '输入 https://... 或保留默认 mock://erp... 演示端点',
    webhookSimulateBtn: '模拟推送 ERP',
    webhookRealPushBtn: '真实 HTTP POST',
    webhookPayloadPreview: '标准 JSON Payload 预览',
    webhookCopyJson: '复制 JSON',
    webhookCopied: '已复制',
    webhookHistoryTitle: '最近推送日志 ({count})',
    webhookNoLogs: '暂无推送记录，点击上方「模拟推送 ERP」即可演示系统对接',
    webhookSuccess: '成功',
    webhookFailed: '失败',
    toastWebhookSent: 'Webhook 推送已执行',

    // 模板管理视图
    tplSidebarTitle: '提取模板库 ({count})',
    tplNewBtn: '新建自定义模板',
    tplBuiltinBadge: '内置',
    tplCustomBadge: '自定义',
    tplEditorCreateTitle: '新建自定义提取模板',
    tplEditorEditTitle: '编辑模板配置',
    tplEditorReadonlyHint: '内置演示模板不支持删除，可点击「复制为新模板」快速二开',
    tplLoadLogisticsPreset: '一键载入行业草稿：跨境物流运单',
    tplCloneBtn: '复制为新模板',
    tplNameLabel: '模板名称',
    tplNamePlaceholder: '例如：跨境物流运单 / 医疗报销单 / 采购对账单',
    tplCategoryLabel: '业务场景分类',
    tplDescLabel: '用途描述',
    tplDescPlaceholder: '简要说明此模板适用于哪类单据...',
    tplPromptLabel: 'AI 提取指令 (System Prompt)',
    tplPromptPlaceholder: '给所选大模型引擎（OpenAI / Gemini / Claude / 私有化模型）的全局提取规则与格式要求...',
    tplFieldsHeader: '结构化字段 Schema ({count})',
    tplAddFieldBtn: '添加字段',
    tplFieldLabelCol: '中文展示名',
    tplFieldKeyCol: '英文 Key',
    tplFieldTypeCol: '类型',
    tplFieldReqCol: '必填',
    tplFieldDescCol: '提取规则提示',
    tplFieldExampleCol: '示例值',
    tplSaveBtn: '保存模板',
    tplDeleteBtn: '删除模板',
    toastTplCreated: '自定义模板已创建，现已可用于上传提取！',
    toastTplUpdated: '模板配置已更新',
    toastTplDeleted: '自定义模板已删除',
    errTplNeedName: '请填写模板名称并至少保留 1 个有效字段',
    catFinance: '财务票据',
    catLegal: '法务合同',
    catHr: '人力资源',
    catLogistics: '物流供应链',
    catMedical: '医疗健康',
    catCustom: '自定义行业',

    // Phase 5: ROI 质量与成本数据看板
    navAnalytics: 'ROI 看板',
    analyticsTitle: 'AI 提取质量与业务 ROI 观测看板',
    analyticsSubtitle:
      '基于人工 Diff 校对闭环统计已审核文档的人工一致率（未修改率）、工时节省与真实 API Token 成本（Demo 数据不计入费用）',
    kpiDocsTitle: '累计处理文档',
    kpiDocsSub: '共 {pages} 页 · 已审核入库 {approved} 份',
    kpiAccuracyTitle: '人工一致率（已审核）',
    kpiAccuracySub: '提取 {fields} 字段 · 人工修正 {edits} 处',
    kpiSavedTitle: '预估节省人工工时',
    kpiSavedUnitMin: '{val} 分钟',
    kpiSavedUnitHr: '{val} 小时',
    kpiSavedSub: '按人工每字段录入+复核 22 秒估算',
    kpiCostTitle: '平均耗时 / 预估 API 成本',
    kpiCostSub: '真实 API {tokens} Tokens（不含 Demo）· Webhook {wh} 次',
    sectionTemplateStats: '各业务模板处理量与人工一致率',
    sectionProviderStats: '多模型路由分布与性能',
    sectionTopEdited: '高频人工 Diff 纠错字段（Prompt 迭代洞察）',
    sectionTopEditedSub:
      '系统自动聚合人工修改最频繁的字段，帮助团队针对性微调模板 Prompt 提示词以减少人工修订',
    noAnalyticsDataTitle: '当前暂无统计数据',
    noAnalyticsDataSub:
      '前往工作台点击 1~2 张商业样本卡片并完成一次人工 Diff 修正，这里将立刻生成完整的 ROI 与人工一致率分析！',
    goToWorkspaceBtn: '前往工作台体验样本',
    editsTimesBadge: '修正 {count} 次',
    promptTipBadge: '建议优化该字段 Prompt',
    noEditsYetHint: '目前还没有人工修正记录——试着在工作台修正一个低置信度字段并保存即可触发 Prompt 洞察分析！',
    docsUnit: '{count} 份',
    approvedUnit: '{count} 份入库',
    avgLatencyLabel: '平均耗时',
  },
  en: {
    pageTitle: 'DocPulse AI — Intelligent Document Extraction & Review Workbench',
    brandBadge: 'IDP Workbench',
    backToList: 'Back to Queue',
    serviceOnline: 'API Online',
    serviceWaking: 'Waking API...',
    wakingBannerTitle: 'Waking the demo server from cold start (typically 5–10s) — commercial samples will load automatically...',
    wakingBannerAttempt: 'Auto-retrying ({attempt}/{max})',
    loadingTemplates: 'Loading schema templates...',
    retryNow: 'Retry now',
    configuredShort: 'Ready',
    unconfiguredShort: 'No Key',
    byokReadyBadge: 'Model-Agnostic · BYOK Ready',
    byokActiveBadge: 'BYOK Active: {providers}',
    byokTooltip: 'Bring Your Own Key (OpenAI, Gemini, Claude) or connect Self-Hosted LLMs (Ollama, vLLM, Azure OpenAI) for GDPR-compliant zero-egress deployment',
    refresh: 'Refresh',
    refreshTooltip: 'Refresh system status & task queue',

    heroBadge: 'Model-Agnostic BYOK · Visual BBox Grounding · Human-in-the-Loop',
    heroTitle: 'Upload unstructured documents for structured extraction & visual grounding in seconds',
    heroSubtitle:
      'Parse PDF & image invoices, contracts, resumes, or custom schemas. Low-confidence fields are auto-flagged with instant click-to-highlight source verification.',
    extractTemplate: 'Schema Template',
    aiEngine: 'AI Engine',
    fieldsUnit: '{count} fields',
    providerAuto: 'Auto Route (Configured BYOK → Demo)',
    providerOpenai: 'OpenAI Vision (GPT-4o)',
    providerGemini: 'Google Gemini Vision + BBox',
    providerClaude: 'Anthropic Claude Vision',
    providerCustom: 'Self-Hosted / OpenAI-Compatible (Ollama · vLLM · Azure)',
    providerDemo: 'Built-in Demo Engine (No Key)',
    providerAutoShort: 'Auto Route',
    providerOpenaiShort: 'OpenAI Vision',
    providerGeminiShort: 'Gemini Vision',
    providerClaudeShort: 'Claude Vision',
    providerCustomShort: 'Self-Hosted / Custom',
    providerDemoShort: 'Demo Engine',
    noKeyTag: '(No Key)',

    dropTitle: 'Drag & drop PDF / image documents here, or click to upload',
    dropSubtitle: 'Supports multi-page PDF, PNG, JPG, WEBP up to 20MB per file',
    chooseLocalFile: 'Choose Local File',
    cameraCapture: 'Camera / Photo Capture',
    processingHint: 'Rendering pages, extracting structured fields & aligning source BBox coordinates...',

    demoSectionTitle: 'Try Instant Commercial Demo Samples (Zero Setup)',
    demoSectionSubtitle:
      'Click any card to generate a realistic English PDF sample and launch the split-screen workbench (Engine: {provider}; auto-falls back to Demo without API keys)',
    demoCardAction: 'Launch Grounding & Review Demo',

    recentTasksTitle: 'Recent Extraction Tasks ({count})',
    recentTasksEmpty:
      'No documents processed yet. Click any commercial sample card above or upload your own file to start!',
    colDocName: 'Document',
    colTemplate: 'Template',
    colEngineLatency: 'Engine / Latency',
    colReviewHint: 'Review Flags',
    colStatus: 'Status',
    colTime: 'Created',
    colAction: 'Actions',
    pagesUnit: '{count}p',
    lowConfHint: '{count} flagged to review',
    allHighConf: 'All high confidence',
    openWorkbench: 'Review',
    deleteDoc: 'Delete',

    statusReviewing: 'In Review',
    statusApproved: 'Approved',
    statusRejected: 'Rejected',
    statusProcessing: 'Processing',
    statusFailed: 'Failed',

    metaEngine: 'Engine: {provider} ({model})',
    metaLatency: 'Latency: {ms}ms',
    metaGrounded: 'Grounded: {located}/{total} fields',
    reExtract: 'Re-extract',
    tabCanvas: 'Source ({count}p)',
    tabForm: 'Fields ({count})',

    prevPage: 'Previous page',
    nextPage: 'Next page',
    pageIndicator: 'Page {current} / {total}',
    pageBoxesCount: '{count} grounded regions on page',
    allBoxes: 'All Boxes',
    activeBoxOnly: 'Active Only',
    toggleBoxesTooltip: 'Toggle all bounding boxes or only the active field',
    zoomOut: 'Zoom out',
    zoomIn: 'Zoom in',
    fitWidth: 'Fit width',
    noPreviewPage: 'No preview page available',
    legendHighConf: 'High-confidence BBox',
    legendLowConf: 'Low-confidence alert (<80%)',
    canvasBottomTip: 'Click any highlighted box to jump directly to the form field',
    boxTooltip: '{label} (Confidence {percent}%)',

    extractedFieldsTitle: 'Extracted Fields ({count})',
    lowConfBadge: '{count} low-conf',
    allClearBadge: 'All Clear',
    showAllFields: 'Show All Fields',
    onlyLowConfFields: 'Flagged Only',
    needsReviewPrefix: 'Check ',
    locatedPageTooltip: 'Click to highlight source on Page {page}',
    unlocatedTooltip: 'No bounding box matched',
    inputPlaceholder: 'Enter {label}',
    ruleHint: 'Extraction rule: {desc}',
    noFilteredFields: 'No fields match the current filter',
    workbenchFooterLeft: 'Click any field to auto-scroll & highlight source',
    workbenchFooterRight: 'Phase 3 adds inline Diff audit & approval workflow',

    busyUploading: 'Parsing & extracting "{name}"...',
    busyLoadingDemo: 'Generating English commercial sample & grounding BBoxes...',
    busyOpening: 'Opening verification workbench...',
    errBackendOffline: 'Cannot reach backend API. Ensure FastAPI is running on port 8000.',
    errUploadFailed: 'Document extraction failed',
    errLoadDemoFailed: 'Failed to load demo sample',
    errOpenFailed: 'Failed to open document',
    errDeleteFailed: 'Failed to delete document',
    errReExtractFailed: 'Re-extraction failed',
    errReviewFailed: 'Failed to save review decision',
    errResetFailed: 'Failed to reset to AI values',

    // Phase 3: Human Diff Review & Approval Workflow
    legendReviewed: 'Verified',
    legendEdited: 'Edited',
    legendAiSource: 'AI Source',
    citationBoxPrefix: 'AI Source [{index}]',
    tabFieldsReview: 'Fields ({count})',
    tabDiffAudit: 'Diff Audit ({count})',
    tabAskAi: 'Ask AI',
    askAiGroundedBanner: 'Strict document grounding · Click any citation to highlight exact PDF source',
    askAiClearChat: 'Clear',
    askAiWelcomeTitle: 'Grounded Document Q&A Assistant',
    askAiWelcomeSubtitle: 'Ask natural-language questions about tax discrepancies, legal risks, payment terms, or candidate fit. Every answer links to clickable visual PDF bounding boxes, with strict abstention when evidence is missing.',
    askAiSuggestedLabel: 'Suggested Questions',
    askAiGroundedTag: 'Grounded · {count} source(s)',
    askAiNotFoundTag: 'Not in document (Anti-Hallucination)',
    askAiCitationsTitle: 'Click any citation to highlight on document',
    askAiAddToNotes: 'Add to Reviewer Notes',
    askAiAddedToNotes: 'Added to Notes',
    askAiThinking: 'Analyzing document & grounding BBox citations...',
    askAiInputPlaceholder: 'Ask anything about this document (e.g. tax rate, liability cap)...',
    askAiSend: 'Ask',
    askAiErrorFallback: 'Failed to answer question. Please check provider settings.',
    nextFlaggedBtn: 'Next Flagged',
    nextFlaggedTooltip: 'Jump to next low-confidence or unverified field (Alt+↓)',
    editedBadge: 'Edited',
    confirmedBadge: 'Verified',
    markConfirmTooltip: 'Mark field as verified (Ctrl+Enter inside input)',
    revertFieldTooltip: 'Revert to original AI extracted value',
    revertShort: 'Revert',
    aiOriginalLabel: 'AI Original',
    humanFixedLabel: 'Human Fix',
    emptyValuePlaceholder: '(empty)',

    metricAiAccuracy: 'Human Agreement (Unedited)',
    metricEditedCount: 'Human Corrections',
    metricReviewProgress: 'Review Progress',
    diffEmptyTitle: 'No manual edits yet',
    diffEmptySubtitle: 'Modify any extracted field in the Fields tab to generate a live before/after audit trail here',
    clickToLocateOriginal: 'Locate',
    reviewerNoteLabel: 'Reviewer Notes / Audit Remarks',
    reviewerNotePlaceholder: 'Add verification remarks, tax discrepancy notes, or rejection reason...',
    resetAllToAi: 'Reset All to AI Output',

    saveDraft: 'Save Draft',
    rejectDoc: 'Reject',
    approveDoc: 'Approve & Commit',
    reopenDoc: 'Unlock to Edit',
    unsavedChanges: 'Unsaved edits',
    allSaved: 'Synced',
    bannerApproved: 'Approved & locked at {time} (Human Agreement: {acc}%, {edited} human fix(es))',
    bannerRejected: 'Document marked as rejected. Unlock to edit or re-extract with another AI engine.',
    shortcutHint: 'Shortcuts: Alt+↓ Next Flagged · Ctrl+Enter Confirm & Next · Ctrl+S Save',
    toastDraftSaved: 'Draft & Diff audit trail saved',
    toastApproved: 'Approved! Structured data & Diff audit committed',
    toastRejected: 'Document marked as rejected',
    toastReopened: 'Document unlocked for editing',
    toastResetDone: 'All fields reset to original AI output',

    // Phase 4: Custom Templates, Batch Queue, Export & Webhook Integration
    navWorkspace: 'Workbench',
    navTemplates: 'Templates ({count})',
    dropMultiHint: 'Drag & drop single or multiple PDF / image files for batch extraction (up to 20MB each)',
    batchQueueTitle: 'Batch Extraction Queue ({done}/{total})',
    batchStatusQueued: 'Queued',
    batchStatusUploading: 'Extracting...',
    batchStatusDone: 'Done',
    batchStatusError: 'Failed',
    batchClearDone: 'Clear',
    batchOpenItem: 'Review',

    selectedCountLabel: '{count} selected',
    exportExcel: 'Export Excel (.xlsx)',
    exportCsv: 'Export CSV',
    exportJson: 'Export JSON',
    exportBtn: 'Export',
    webhookBtn: 'Webhook Push',
    toastExportDone: 'Export file generated and downloading',
    errExportFailed: 'Export failed',

    // Webhook Modal
    webhookModalTitle: 'Enterprise Webhook Integration',
    webhookModalSubtitle: 'Push verified structured JSON & Diff audit logs directly to ERP, CRM, or Airtable/Zapier endpoints',
    webhookTargetUrl: 'Target Webhook URL',
    webhookUrlPlaceholder: 'Enter https://... or keep mock://erp... for instant demo',
    webhookSimulateBtn: 'Simulate ERP Push',
    webhookRealPushBtn: 'Send Live HTTP POST',
    webhookPayloadPreview: 'JSON Payload Preview',
    webhookCopyJson: 'Copy JSON',
    webhookCopied: 'Copied',
    webhookHistoryTitle: 'Recent Delivery Logs ({count})',
    webhookNoLogs: 'No deliveries yet. Click "Simulate ERP Push" above to test integration.',
    webhookSuccess: 'Success',
    webhookFailed: 'Failed',
    toastWebhookSent: 'Webhook delivery recorded',

    // Template Manager
    tplSidebarTitle: 'Schema Templates ({count})',
    tplNewBtn: 'New Template',
    tplBuiltinBadge: 'Built-in',
    tplCustomBadge: 'Custom',
    tplEditorCreateTitle: 'Create Custom Extraction Template',
    tplEditorEditTitle: 'Template Schema Editor',
    tplEditorReadonlyHint: 'Built-in templates cannot be deleted. Click "Clone" to customize your own version.',
    tplLoadLogisticsPreset: 'Load Sample Draft: Air Waybill / Logistics',
    tplCloneBtn: 'Clone as New',
    tplNameLabel: 'Template Name',
    tplNamePlaceholder: 'e.g., Freight Air Waybill / Medical Claim / Purchase Order',
    tplCategoryLabel: 'Industry Category',
    tplDescLabel: 'Description',
    tplDescPlaceholder: 'Describe which documents this schema targets...',
    tplPromptLabel: 'AI System Prompt',
    tplPromptPlaceholder: 'Global extraction rules and formatting constraints for your selected LLM engine...',
    tplFieldsHeader: 'Structured Fields Schema ({count})',
    tplAddFieldBtn: 'Add Field',
    tplFieldLabelCol: 'Display Label',
    tplFieldKeyCol: 'Field Key',
    tplFieldTypeCol: 'Type',
    tplFieldReqCol: 'Req',
    tplFieldDescCol: 'Prompt Hint',
    tplFieldExampleCol: 'Example',
    tplSaveBtn: 'Save Template',
    tplDeleteBtn: 'Delete Template',
    toastTplCreated: 'Custom template created and ready for extraction!',
    toastTplUpdated: 'Template schema updated',
    toastTplDeleted: 'Custom template deleted',
    errTplNeedName: 'Please enter a template name and at least 1 valid field',
    catFinance: 'Finance',
    catLegal: 'Legal',
    catHr: 'HR / Recruiting',
    catLogistics: 'Logistics',
    catMedical: 'Healthcare',
    catCustom: 'Custom',

    // Phase 5: ROI & Quality Analytics Dashboard
    navAnalytics: 'ROI Analytics',
    analyticsTitle: 'AI Extraction Quality & Business ROI Dashboard',
    analyticsSubtitle:
      'Measures approved-document human agreement (unedited field rate), estimated manual time saved, and real LLM token cost (demo runs excluded)',
    kpiDocsTitle: 'Documents Processed',
    kpiDocsSub: '{pages} pages total · {approved} approved & committed',
    kpiAccuracyTitle: 'Human Agreement (Approved)',
    kpiAccuracySub: '{fields} fields extracted · {edits} human edits',
    kpiSavedTitle: 'Est. Manual Time Saved',
    kpiSavedUnitMin: '{val} min',
    kpiSavedUnitHr: '{val} hrs',
    kpiSavedSub: 'Benchmarked at 22 sec manual entry & check per field',
    kpiCostTitle: 'Avg Latency / Est. API Cost',
    kpiCostSub: '{tokens} real API tokens (excl. demo) · {wh} webhooks',
    sectionTemplateStats: 'Volume & Human Agreement by Schema Template',
    sectionProviderStats: 'Multi-Model Routing & Latency Breakdown',
    sectionTopEdited: 'Most Frequently Corrected Fields (Prompt Tuning Insights)',
    sectionTopEditedSub:
      'Aggregates recurring human Diff corrections so engineering teams know exactly which field prompts to refine next',
    noAnalyticsDataTitle: 'No analytics data yet',
    noAnalyticsDataSub:
      'Run 1–2 commercial demo samples in the Workbench and make a human Diff edit to populate live ROI & human agreement metrics.',
    goToWorkspaceBtn: 'Launch Workbench Demo',
    editsTimesBadge: 'Edited {count}x',
    promptTipBadge: 'Tune Field Prompt',
    noEditsYetHint: 'No human corrections logged yet — try fixing a flagged low-confidence field in the Workbench to trigger Prompt insights!',
    docsUnit: '{count} docs',
    approvedUnit: '{count} approved',
    avgLatencyLabel: 'Avg latency',
  },
};

const BUILTIN_TEMPLATE_NAMES_EN: Record<string, string> = {
  tpl_invoice_cn: 'Commercial Invoice / Receipt',
  tpl_contract_cn: 'Commercial Contract Key Clauses',
  tpl_resume_cn: 'Candidate Resume Parser',
  tpl_bill_of_lading: 'Ocean Bill of Lading',
};

const BUILTIN_FIELD_LABELS_EN: Record<string, string> = {
  invoice_number: 'Invoice Number',
  issue_date: 'Issue Date',
  buyer_name: 'Buyer / Bill To',
  buyer_tax_id: 'Buyer Tax ID / EIN',
  seller_name: 'Seller / Vendor',
  item_summary: 'Primary Line Item',
  amount_excl_tax: 'Subtotal (Excl. Tax)',
  tax_amount: 'Tax Amount',
  total_amount: 'Total Amount Due',
  line_items: 'Line Items Table',

  contract_title: 'Contract Title',
  contract_no: 'Contract Number',
  party_a: 'Client (Party A)',
  party_b: 'Vendor (Party B)',
  contract_amount: 'Total Contract Value',
  effective_date: 'Effective Date',
  delivery_deadline: 'Delivery Deadline',
  payment_terms: 'Payment Terms & Schedule',
  liability_clause: 'Liability & Governing Law',

  candidate_name: 'Candidate Name',
  target_role: 'Target Role',
  phone: 'Phone Number',
  email: 'Email Address',
  years_experience: 'Years of Experience',
  education: 'Highest Education',
  latest_company: 'Latest Company & Title',
  core_skills: 'Core Technical Skills',
  expected_salary: 'Expected Compensation',

  bl_number: 'B/L Number',
  shipper: 'Shipper',
  consignee: 'Consignee',
  notify_party: 'Notify Party',
  vessel: 'Vessel Name',
  voyage: 'Voyage No.',
  port_of_loading: 'Port of Loading (POL)',
  port_of_discharge: 'Port of Discharge (POD)',
  container_numbers: 'Container Numbers',
  container_count: 'Container Count',
  package_count: 'Package Count',
  package_unit: 'Package Unit',
  gross_weight_kg: 'Gross Weight (KG)',
  volume_cbm: 'Volume (CBM)',
  goods_description: 'Goods Description',
  shipped_date: 'Shipped on Board Date',
};

const BUILTIN_FIELD_DESC_EN: Record<string, string> = {
  invoice_number: 'Unique invoice reference number on header',
  issue_date: 'Invoice issue date formatted as YYYY-MM-DD',
  buyer_name: 'Full legal name of the billed customer organization',
  buyer_tax_id: 'Customer Tax ID / EIN / VAT registration number',
  seller_name: 'Full legal name of the issuing vendor',
  item_summary: 'Main billed product or service description',
  amount_excl_tax: 'Numeric subtotal before taxes',
  tax_amount: 'Numeric sales tax or VAT amount',
  total_amount: 'Numeric grand total payable',
  line_items: 'Multi-row billed products or services table (description, qty, unit price, amount)',

  contract_title: 'Main title on the front page of the agreement',
  contract_no: 'Reference code or contract ID',
  party_a: 'Client or commissioning entity legal name',
  party_b: 'Vendor or service provider legal name',
  contract_amount: 'Total contract value in numeric format',
  effective_date: 'Agreement signing or effective date (YYYY-MM-DD)',
  delivery_deadline: 'Final delivery or acceptance deadline date',
  payment_terms: 'Milestone payment schedule and percentages',
  liability_clause: 'Liquidated damages rate and dispute jurisdiction',

  candidate_name: 'Candidate full name at top of resume',
  target_role: 'Target position or current headline title',
  phone: 'Primary contact phone number',
  email: 'Primary email address',
  years_experience: 'Total full-time professional years (numeric)',
  education: 'University, major, and highest degree',
  latest_company: 'Most recent employer name and role',
  core_skills: 'Comma-separated technical skill keywords',
  expected_salary: 'Target salary or compensation range',

  bl_number: 'Carrier Bill of Lading reference number',
  shipper: 'Shipper legal company name (excluding address and contact details)',
  consignee: 'Consignee legal company name or To Order heading',
  notify_party: 'Notify party legal company name',
  vessel: 'Ocean vessel name without voyage suffix',
  voyage: 'Voyage number with direction letter (without V. prefix)',
  port_of_loading: 'Port of loading name (city/port only)',
  port_of_discharge: 'Port of discharge name (city/port only)',
  container_numbers: 'Comma-separated ISO container IDs across all pages (excluding seal numbers)',
  container_count: 'Declared total integer number of containers',
  package_count: 'Total shipment package count (numeric)',
  package_unit: 'Standardized package unit (e.g. CTNS, DRUMS, ISO TANKS)',
  gross_weight_kg: 'Total shipment gross weight normalized in KG',
  volume_cbm: 'Total shipment measurement normalized in CBM',
  goods_description: 'Concise cargo commodity name',
  shipped_date: 'Shipped on board date formatted as YYYY-MM-DD',
};

function detectInitialLocale(): Locale {
  if (typeof window === 'undefined') return 'en';
  const params = new URLSearchParams(window.location.search);
  const urlLang = params.get('lang');
  if (urlLang === 'en' || urlLang === 'zh') {
    window.localStorage.setItem(STORAGE_KEY, urlLang);
    return urlLang;
  }
  const saved = window.localStorage.getItem(STORAGE_KEY);
  if (saved === 'en' || saved === 'zh') return saved;
  if (import.meta.env.VITE_WINDOWS_DEFAULT_LANG === 'en') return 'en';
  return window.location.hostname === '127.0.0.1' || navigator.language.startsWith('zh') ? 'zh' : 'en';
}

interface I18nContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  localizeTemplateName: (templateId: string, fallback: string) => string;
  localizeFieldLabel: (fieldKey: string, fallback: string) => string;
  localizeFieldDesc: (fieldKey: string, fallback?: string) => string | undefined;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(detectInitialLocale);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    window.localStorage.setItem(STORAGE_KEY, next);
    const url = new URL(window.location.href);
    url.searchParams.set('lang', next);
    window.history.replaceState({}, '', url.toString());
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale === 'en' ? 'en' : 'zh-CN';
    document.title = MESSAGES[locale].pageTitle;
  }, [locale]);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      let text = MESSAGES[locale][key] ?? MESSAGES.zh[key] ?? key;
      if (vars) {
        for (const [k, v] of Object.entries(vars)) {
          text = text.replaceAll(`{${k}}`, String(v));
        }
      }
      return text;
    },
    [locale]
  );

  const localizeTemplateName = useCallback(
    (templateId: string, fallback: string) => {
      if (locale === 'en' && BUILTIN_TEMPLATE_NAMES_EN[templateId]) {
        return BUILTIN_TEMPLATE_NAMES_EN[templateId];
      }
      return fallback;
    },
    [locale]
  );

  const localizeFieldLabel = useCallback(
    (fieldKey: string, fallback: string) => {
      if (locale === 'en' && BUILTIN_FIELD_LABELS_EN[fieldKey]) {
        return BUILTIN_FIELD_LABELS_EN[fieldKey];
      }
      return fallback;
    },
    [locale]
  );

  const localizeFieldDesc = useCallback(
    (fieldKey: string, fallback?: string) => {
      if (locale === 'en' && BUILTIN_FIELD_DESC_EN[fieldKey]) {
        return BUILTIN_FIELD_DESC_EN[fieldKey];
      }
      return fallback;
    },
    [locale]
  );

  const value = useMemo(
    () => ({
      locale,
      setLocale,
      t,
      localizeTemplateName,
      localizeFieldLabel,
      localizeFieldDesc,
    }),
    [locale, setLocale, t, localizeTemplateName, localizeFieldLabel, localizeFieldDesc]
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error('useI18n must be used within I18nProvider');
  }
  return ctx;
}

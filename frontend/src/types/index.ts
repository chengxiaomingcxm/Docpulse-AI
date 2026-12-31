export type FieldType =
  | 'text'
  | 'number'
  | 'currency'
  | 'date'
  | 'email'
  | 'phone'
  | 'list'
  | 'table';

export type DocumentStatus =
  | 'pending'
  | 'processing'
  | 'reviewing'
  | 'approved'
  | 'rejected'
  | 'failed';

export type ProviderType = 'openai' | 'gemini' | 'claude' | 'custom' | 'demo';
export type ByokProvider = 'openai' | 'gemini' | 'claude' | 'custom';
export type SelectableProvider = 'auto' | ProviderType;
export type ReviewAction = 'save_draft' | 'approve' | 'reject' | 'reopen';
export type ExportFormat = 'ledger' | 'xlsx' | 'csv' | 'json';
export type NavTab = 'workspace' | 'templates' | 'analytics';

export interface RuntimeByokConfig {
  provider: ByokProvider;
  apiKey: string;
  baseUrl?: string;
  model?: string;
}

export interface TableColumnDef {
  key: string;
  label: string;
  type?: string;
  required?: boolean;
}

export interface ValidationRule {
  id: string;
  type: 'math_sum' | 'table_sum' | 'date_order' | 'regex' | 'bol';
  aliases?: Record<string, string>;
  name_zh?: string;
  name_en?: string;
  severity?: 'error' | 'warning';
  number_format?: 'auto' | 'us' | 'eu';
  left_keys?: string[];
  right_key?: string;
  table_key?: string;
  column_key?: string;
  target_key?: string;
  start_key?: string;
  end_key?: string;
  field_key?: string;
  pattern?: string;
  tolerance?: number;
}

export interface ValidationRowIssue {
  row_index: number;
  column_key: string;
  reason: 'missing' | 'invalid';
  raw_value: string;
}

export interface ValidationResultItem {
  rule_id: string;
  type: string;
  name_zh: string;
  name_en: string;
  passed: boolean;
  severity: 'error' | 'warning' | string;
  involved_keys: string[];
  delta: string | null;
  issue_code?: string | null;
  row_issues?: ValidationRowIssue[];
  message_zh: string;
  message_en: string;
}

export interface TemplateBreakdownItem {
  template_id: string;
  template_name: string;
  doc_count: number;
  approved_count: number;
  avg_accuracy_pct: number | null;
  total_edits: number;
}

export interface ProviderBreakdownItem {
  provider: string;
  doc_count: number;
  avg_latency_ms: number;
  total_tokens: number;
}

export interface TopEditedFieldItem {
  field_key: string;
  field_label: string;
  edit_count: number;
  sample_old: string;
  sample_new: string;
}

export interface AnalyticsOverview {
  total_documents: number;
  demo_documents?: number;
  real_documents?: number;
  approved_documents: number;
  reviewing_documents: number;
  rejected_documents: number;
  total_pages: number;
  total_fields_extracted: number;
  total_human_edits: number;
  avg_accuracy_pct: number | null;
  avg_latency_ms: number;
  total_tokens: number;
  estimated_cost_usd: number;
  estimated_minutes_saved: number;
  webhook_deliveries_success: number;
  by_template: TemplateBreakdownItem[];
  by_provider: ProviderBreakdownItem[];
  top_edited_fields: TopEditedFieldItem[];
}

export interface ReviewFieldPatch {
  key: string;
  value: string | number | Record<string, unknown>[] | null;
  reviewed: boolean;
}

export interface TemplatePayload {
  name: string;
  category: string;
  description: string;
  system_prompt: string;
  fields_schema: TemplateFieldSchema[];
  validation_rules?: ValidationRule[];
}

export interface WebhookLogItem {
  id: string;
  document_id: string;
  target_url: string;
  status_code: number;
  success: boolean;
  response_excerpt: string;
  signature_header?: string;
  created_at: string;
}

export interface AsyncUploadAccepted {
  document_id: string;
  filename: string;
  status: string;
  stage: 'rendering' | 'classifying' | 'extracting' | 'validating' | 'completed' | 'failed';
  progress: number;
}

export interface DocumentJobStatus {
  document_id: string;
  filename: string;
  status: DocumentStatus;
  stage: 'rendering' | 'classifying' | 'extracting' | 'validating' | 'completed' | 'failed';
  progress: number;
  template_id: string;
  template_name: string;
  auto_classified: boolean;
  classification_confidence: number | null;
  error_message: string | null;
}

export interface BatchUploadItem {
  starts?: number;
  geminiRequests?: number;
  id: string;
  filename: string;
  status: 'queued' | 'uploading' | 'done' | 'error' | 'unknown';
  documentId?: string;
  progress?: number;
  routedTemplateName?: string;
  templateId?: string;
  autoClassified?: boolean;
  error?: string;
}

export interface TemplateFieldSchema {
  key: string;
  label: string;
  field_type: FieldType;
  required: boolean;
  description: string;
  example: string;
  columns?: TableColumnDef[];
}

export interface Template {
  id: string;
  name: string;
  category: string;
  description: string;
  fields_schema: TemplateFieldSchema[];
  validation_rules?: ValidationRule[];
  system_prompt: string;
  is_builtin: boolean;
  created_at: string;
  updated_at: string;
}

export interface ExtractedFieldItem {
  key: string;
  label: string;
  field_type: string;
  value: string | number | Record<string, unknown>[] | null;
  confidence: number;
  page: number;
  bbox: [number, number, number, number] | null;
  reviewed: boolean;
  modified: boolean;
}

export interface DiffRecordItem {
  key: string;
  label: string;
  old_value: unknown;
  new_value: unknown;
  edited_at: string;
}

export interface PageMetaItem {
  page: number;
  image_url: string;
  width: number;
  height: number;
}

export interface Extraction {
  id: string;
  document_id: string;
  ai_fields: ExtractedFieldItem[];
  reviewed_fields: ExtractedFieldItem[];
  diff_records: DiffRecordItem[];
  total_fields: number;
  modified_fields_count: number;
  low_confidence_count: number;
  accuracy_score: number;
  reviewer_note: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentListItem {
  id: string;
  template_id: string;
  template_name: string;
  filename: string;
  content_type: string;
  file_size: number;
  page_count: number;
  status: DocumentStatus;
  provider: string;
  model_name: string;
  processing_ms: number;
  is_demo_sample: boolean;
  auto_classified?: boolean;
  classification_confidence?: number | null;
  classification_reason?: string | null;
  has_results: boolean;
  low_confidence_count: number;
  modified_fields_count: number;
  accuracy_score: number | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface DocumentDetail {
  id: string;
  template_id: string;
  template: Template | null;
  filename: string;
  content_type: string;
  file_size: number;
  page_count: number;
  pages_meta: PageMetaItem[];
  status: DocumentStatus;
  provider: string;
  model_name: string;
  error_message: string | null;
  processing_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  is_demo_sample: boolean;
  auto_classified?: boolean;
  classification_confidence?: number | null;
  classification_reason?: string | null;
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
  extraction: Extraction | null;
  validation_results?: ValidationResultItem[];
}

export interface DemoSampleInfo {
  key: string;
  title: string;
  subtitle: string;
  template_id: string;
  filename: string;
  badge: string;
}

export interface ProviderStatusInfo {
  configured: boolean;
  model: string;
  capability: string;
}

export interface SystemStatus {
  status: string;
  app_name: string;
  providers: Record<ProviderType, ProviderStatusInfo>;
  template_count: number;
  document_count: number;
  public_demo?: boolean;
}

export interface QACitationItem {
  index: number;
  page: number;
  quote: string;
  bbox: [number, number, number, number] | null;
  label: string;
}

export interface QAHistoryMessage {
  role: 'user' | 'assistant';
  content: string;
}

export interface DocumentAskResponse {
  answer: string;
  grounded: boolean;
  citations: QACitationItem[];
  suggested_followups: string[];
  provider: string;
  model_name: string;
  processing_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
}

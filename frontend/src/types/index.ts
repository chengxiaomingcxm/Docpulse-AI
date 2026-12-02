export type FieldType =
  | 'text'
  | 'number'
  | 'currency'
  | 'date'
  | 'email'
  | 'phone'
  | 'list';

export type DocumentStatus =
  | 'pending'
  | 'processing'
  | 'reviewing'
  | 'approved'
  | 'rejected'
  | 'failed';

export type ProviderType = 'openai' | 'gemini' | 'claude' | 'custom' | 'demo';
export type SelectableProvider = 'auto' | ProviderType;
export type ReviewAction = 'save_draft' | 'approve' | 'reject' | 'reopen';
export type ExportFormat = 'xlsx' | 'csv' | 'json';
export type NavTab = 'workspace' | 'templates' | 'analytics';

export interface TemplateBreakdownItem {
  template_id: string;
  template_name: string;
  doc_count: number;
  approved_count: number;
  avg_accuracy_pct: number;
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
  approved_documents: number;
  reviewing_documents: number;
  rejected_documents: number;
  total_pages: number;
  total_fields_extracted: number;
  total_human_edits: number;
  avg_accuracy_pct: number;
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
  value: string | number | null;
  reviewed: boolean;
}

export interface TemplatePayload {
  name: string;
  category: string;
  description: string;
  system_prompt: string;
  fields_schema: TemplateFieldSchema[];
}

export interface WebhookLogItem {
  id: string;
  document_id: string;
  target_url: string;
  status_code: number;
  success: boolean;
  response_excerpt: string;
  created_at: string;
}

export interface BatchUploadItem {
  id: string;
  filename: string;
  status: 'queued' | 'uploading' | 'done' | 'error';
  documentId?: string;
  error?: string;
}

export interface TemplateFieldSchema {
  key: string;
  label: string;
  field_type: FieldType;
  required: boolean;
  description: string;
  example: string;
}

export interface Template {
  id: string;
  name: string;
  category: string;
  description: string;
  fields_schema: TemplateFieldSchema[];
  system_prompt: string;
  is_builtin: boolean;
  created_at: string;
  updated_at: string;
}

export interface ExtractedFieldItem {
  key: string;
  label: string;
  field_type: string;
  value: string | number | null;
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
  created_at: string;
  updated_at: string;
  reviewed_at: string | null;
  extraction: Extraction | null;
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

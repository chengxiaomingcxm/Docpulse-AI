import { useEffect, useState } from 'react';
import {
  CopyPlus,
  Layers,
  Loader2,
  Plus,
  Save,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { useI18n } from '../i18n';
import type { FieldType, Template, TemplateFieldSchema, TemplatePayload } from '../types';

interface TemplatesViewProps {
  templates: Template[];
  onCreateTemplate: (payload: TemplatePayload) => Promise<Template | null>;
  onUpdateTemplate: (
    templateId: string,
    payload: TemplatePayload
  ) => Promise<Template | null>;
  onDeleteTemplate: (templateId: string) => Promise<boolean>;
}

const FIELD_TYPES: FieldType[] = [
  'text',
  'number',
  'currency',
  'date',
  'email',
  'phone',
  'list',
];

function emptyField(index: number): TemplateFieldSchema {
  return {
    key: `field_${index + 1}`,
    label: '',
    field_type: 'text',
    required: false,
    description: '',
    example: '',
  };
}

export function TemplatesView({
  templates,
  onCreateTemplate,
  onUpdateTemplate,
  onDeleteTemplate,
}: TemplatesViewProps) {
  const { locale, t, localizeTemplateName, localizeFieldLabel, localizeFieldDesc } =
    useI18n();

  const [selectedId, setSelectedId] = useState<string | 'NEW'>(
    templates[0]?.id ?? 'NEW'
  );
  const [name, setName] = useState('');
  const [category, setCategory] = useState('custom');
  const [description, setDescription] = useState('');
  const [systemPrompt, setSystemPrompt] = useState('');
  const [fields, setFields] = useState<TemplateFieldSchema[]>([emptyField(0)]);
  const [saving, setSaving] = useState(false);
  const [localError, setLocalError] = useState<string | null>(null);

  const selectedTemplate =
    selectedId === 'NEW'
      ? null
      : (templates.find((tpl) => tpl.id === selectedId) ?? null);

  const isBuiltinSelected = Boolean(selectedTemplate?.is_builtin);

  useEffect(() => {
    if (selectedId === 'NEW') return;
    const found = templates.find((tpl) => tpl.id === selectedId);
    if (found) {
      setName(found.name);
      setCategory(found.category);
      setDescription(found.description);
      setSystemPrompt(found.system_prompt);
      setFields(
        found.fields_schema.length > 0 ? found.fields_schema : [emptyField(0)]
      );
      setLocalError(null);
    }
  }, [selectedId, templates]);

  const startCreateNew = () => {
    setSelectedId('NEW');
    setName('');
    setCategory('custom');
    setDescription('');
    setSystemPrompt('');
    setFields([emptyField(0), emptyField(1)]);
    setLocalError(null);
  };

  const handleCloneTemplate = () => {
    if (!selectedTemplate) return;
    setSelectedId('NEW');
    setName(
      `${localizeTemplateName(selectedTemplate.id, selectedTemplate.name)} (${
        locale === 'en' ? 'Copy' : '副本'
      })`
    );
    setCategory(selectedTemplate.category);
    setDescription(selectedTemplate.description);
    setSystemPrompt(selectedTemplate.system_prompt);
    setFields(
      selectedTemplate.fields_schema.map((f) => ({
        ...f,
        label: localizeFieldLabel(f.key, f.label),
        description: localizeFieldDesc(f.key, f.description) ?? f.description,
      }))
    );
    setLocalError(null);
  };

  const handleLoadLogisticsDraft = () => {
    setSelectedId('NEW');
    if (locale === 'en') {
      setName('International Air Waybill / Freight');
      setCategory('logistics');
      setDescription(
        'Extract airway bill number, shipper, consignee, origin/destination ports, gross weight, and total freight charges.'
      );
      setSystemPrompt(
        'You are a global logistics customs specialist. Extract key shipping fields accurately and normalize weights to kg and amounts to numbers.'
      );
      setFields([
        {
          key: 'waybill_number',
          label: 'Air Waybill No.',
          field_type: 'text',
          required: true,
          description: 'Master or House Air Waybill reference number',
          example: 'AWB-176-88294105',
        },
        {
          key: 'shipper_name',
          label: 'Shipper',
          field_type: 'text',
          required: true,
          description: 'Exporting company full name',
          example: 'Shenzhen Apex Electronics Co., Ltd.',
        },
        {
          key: 'consignee_name',
          label: 'Consignee',
          field_type: 'text',
          required: true,
          description: 'Importing receiver full name',
          example: 'Pacific Retail Distribution LLC',
        },
        {
          key: 'origin_port',
          label: 'Port of Loading',
          field_type: 'text',
          required: true,
          description: 'Departure airport or seaport code/name',
          example: 'PVG - Shanghai Pudong',
        },
        {
          key: 'destination_port',
          label: 'Port of Discharge',
          field_type: 'text',
          required: true,
          description: 'Arrival airport or seaport code/name',
          example: 'LAX - Los Angeles',
        },
        {
          key: 'gross_weight_kg',
          label: 'Gross Weight (KG)',
          field_type: 'number',
          required: true,
          description: 'Total gross weight in kilograms',
          example: '428.5',
        },
        {
          key: 'total_freight',
          label: 'Total Freight Charge',
          field_type: 'currency',
          required: true,
          description: 'Total freight cost numeric value',
          example: '3680.00',
        },
      ]);
    } else {
      setName('跨境物流运单 / 提单');
      setCategory('logistics');
      setDescription(
        '自动提取国际空运/海运提单中的运单号、发货人、收货人、起运港/目的港、总毛重及运费金额。'
      );
      setSystemPrompt(
        '你是资深国际货代与报关审核专家。请准确提取运单中的主体、港口代码、毛重与运费，数字与金额统一去符号保留小数。'
      );
      setFields([
        {
          key: 'waybill_number',
          label: '运单号 / 提单号',
          field_type: 'text',
          required: true,
          description: '主运单号（MAWB）或提单编号',
          example: 'AWB-176-88294105',
        },
        {
          key: 'shipper_name',
          label: '发货人 (Shipper)',
          field_type: 'text',
          required: true,
          description: '出口发货公司全称',
          example: '深圳智造精密电子有限公司',
        },
        {
          key: 'consignee_name',
          label: '收货人 (Consignee)',
          field_type: 'text',
          required: true,
          description: '目的港收货企业全称',
          example: 'Pacific Retail Distribution LLC',
        },
        {
          key: 'origin_port',
          label: '起运港',
          field_type: 'text',
          required: true,
          description: '起运机场或港口名称/三字码',
          example: 'PVG 上海浦东',
        },
        {
          key: 'destination_port',
          label: '目的港',
          field_type: 'text',
          required: true,
          description: '目的地机场或港口名称/三字码',
          example: 'LAX 洛杉矶',
        },
        {
          key: 'gross_weight_kg',
          label: '毛重 (KG)',
          field_type: 'number',
          required: true,
          description: '货物总毛重数字（千克）',
          example: '428.5',
        },
        {
          key: 'total_freight',
          label: '运费总额',
          field_type: 'currency',
          required: true,
          description: '总运费金额数字',
          example: '3680.00',
        },
      ]);
    }
    setLocalError(null);
  };

  const updateFieldRow = (
    idx: number,
    patch: Partial<TemplateFieldSchema>
  ) => {
    setFields((prev) =>
      prev.map((row, i) => (i === idx ? { ...row, ...patch } : row))
    );
  };

  const handleSave = async () => {
    const cleanFields = fields
      .map((f) => ({
        ...f,
        key: f.key.trim().replace(/\s+/g, '_').toLowerCase(),
        label: f.label.trim(),
        description: f.description.trim(),
        example: f.example.trim(),
      }))
      .filter((f) => f.key && f.label);

    if (!name.trim() || cleanFields.length === 0) {
      setLocalError(t('errTplNeedName'));
      return;
    }

    setSaving(true);
    setLocalError(null);
    const payload: TemplatePayload = {
      name: name.trim(),
      category,
      description: description.trim(),
      system_prompt: systemPrompt.trim(),
      fields_schema: cleanFields,
    };

    try {
      if (selectedId === 'NEW') {
        const created = await onCreateTemplate(payload);
        if (created) setSelectedId(created.id);
      } else {
        await onUpdateTemplate(selectedId, payload);
      }
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selectedTemplate || selectedTemplate.is_builtin) return;
    setSaving(true);
    try {
      const ok = await onDeleteTemplate(selectedTemplate.id);
      if (ok) {
        const next = templates.find((tpl) => tpl.id !== selectedTemplate.id);
        setSelectedId(next?.id ?? 'NEW');
      }
    } finally {
      setSaving(false);
    }
  };

  return (
    <main className="flex-1 max-w-7xl w-full mx-auto px-4 lg:px-6 py-6">
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
        {/* 左侧模板列表 */}
        <div className="lg:col-span-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
              <Layers className="w-4 h-4 text-indigo-600" />
              {t('tplSidebarTitle', { count: templates.length })}
            </h2>
            <button
              type="button"
              onClick={startCreateNew}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              {t('tplNewBtn')}
            </button>
          </div>

          <div className="space-y-2">
            {templates.map((tpl) => {
              const active = tpl.id === selectedId;
              return (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => setSelectedId(tpl.id)}
                  className={`w-full text-left rounded-xl p-3.5 border transition cursor-pointer ${
                    active
                      ? 'bg-indigo-50/80 border-indigo-400 shadow-xs'
                      : 'bg-white border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-sm text-slate-900 truncate">
                      {localizeTemplateName(tpl.id, tpl.name)}
                    </span>
                    <span
                      className={`text-[10px] font-medium px-2 py-0.5 rounded-full border shrink-0 ${
                        tpl.is_builtin
                          ? 'bg-slate-100 text-slate-600 border-slate-200'
                          : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                      }`}
                    >
                      {tpl.is_builtin ? t('tplBuiltinBadge') : t('tplCustomBadge')}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-500 mt-1">
                    {t('fieldsUnit', { count: tpl.fields_schema.length })} · {tpl.category}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* 右侧可视化 Schema 编辑器 */}
        <div className="lg:col-span-8 rounded-2xl bg-white border border-slate-200 shadow-xs overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                {selectedId === 'NEW'
                  ? t('tplEditorCreateTitle')
                  : t('tplEditorEditTitle')}
              </h3>
              {isBuiltinSelected && (
                <p className="text-[11px] text-slate-500 mt-0.5">
                  {t('tplEditorReadonlyHint')}
                </p>
              )}
            </div>

            <div className="flex items-center gap-2">
              {selectedId === 'NEW' ? (
                <button
                  type="button"
                  onClick={handleLoadLogisticsDraft}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-50 hover:bg-violet-100 text-violet-700 border border-violet-200 text-xs font-semibold transition cursor-pointer"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  {t('tplLoadLogisticsPreset')}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleCloneTemplate}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-slate-50 text-slate-700 border border-slate-200 text-xs font-medium transition cursor-pointer"
                >
                  <CopyPlus className="w-3.5 h-3.5" />
                  {t('tplCloneBtn')}
                </button>
              )}
            </div>
          </div>

          <div className="p-5 space-y-4">
            {localError && (
              <div className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
                {localError}
              </div>
            )}

            {/* 基础元信息 */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="sm:col-span-2 space-y-1">
                <label className="text-xs font-semibold text-slate-700">
                  {t('tplNameLabel')}
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={t('tplNamePlaceholder')}
                  className="w-full h-9 px-3 rounded-lg border border-slate-200 text-xs focus:outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-700">
                  {t('tplCategoryLabel')}
                </label>
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="w-full h-9 px-3 rounded-lg border border-slate-200 text-xs bg-white focus:outline-none focus:border-indigo-500"
                >
                  <option value="finance">{t('catFinance')}</option>
                  <option value="legal">{t('catLegal')}</option>
                  <option value="hr">{t('catHr')}</option>
                  <option value="logistics">{t('catLogistics')}</option>
                  <option value="medical">{t('catMedical')}</option>
                  <option value="custom">{t('catCustom')}</option>
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-700">
                  {t('tplDescLabel')}
                </label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder={t('tplDescPlaceholder')}
                  className="w-full h-9 px-3 rounded-lg border border-slate-200 text-xs focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-slate-700">
                  {t('tplPromptLabel')}
                </label>
                <input
                  type="text"
                  value={systemPrompt}
                  onChange={(e) => setSystemPrompt(e.target.value)}
                  placeholder={t('tplPromptPlaceholder')}
                  className="w-full h-9 px-3 rounded-lg border border-slate-200 text-xs focus:outline-none focus:border-indigo-500"
                />
              </div>
            </div>

            {/* 字段 Schema 表格 */}
            <div className="space-y-2.5 pt-1">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-slate-800">
                  {t('tplFieldsHeader', { count: fields.length })}
                </span>
                <button
                  type="button"
                  onClick={() => setFields((prev) => [...prev, emptyField(prev.length)])}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-medium transition cursor-pointer"
                >
                  <Plus className="w-3.5 h-3.5" />
                  {t('tplAddFieldBtn')}
                </button>
              </div>

              <div className="space-y-2">
                {fields.map((row, idx) => (
                  <div
                    key={idx}
                    className="rounded-xl border border-slate-200 bg-slate-50/60 p-3 space-y-2"
                  >
                    <div className="grid grid-cols-12 gap-2 items-center">
                      <div className="col-span-5 sm:col-span-4">
                        <input
                          type="text"
                          value={row.label}
                          onChange={(e) => updateFieldRow(idx, { label: e.target.value })}
                          placeholder={t('tplFieldLabelCol')}
                          className="w-full h-8 px-2.5 rounded-md border border-slate-200 bg-white text-xs focus:outline-none focus:border-indigo-500"
                        />
                      </div>
                      <div className="col-span-4 sm:col-span-3">
                        <input
                          type="text"
                          value={row.key}
                          onChange={(e) => updateFieldRow(idx, { key: e.target.value })}
                          placeholder={t('tplFieldKeyCol')}
                          className="w-full h-8 px-2.5 rounded-md border border-slate-200 bg-white text-xs font-mono focus:outline-none focus:border-indigo-500"
                        />
                      </div>
                      <div className="col-span-3 sm:col-span-3">
                        <select
                          value={row.field_type}
                          onChange={(e) =>
                            updateFieldRow(idx, {
                              field_type: e.target.value as FieldType,
                            })
                          }
                          className="w-full h-8 px-2 rounded-md border border-slate-200 bg-white text-xs"
                        >
                          {FIELD_TYPES.map((ft) => (
                            <option key={ft} value={ft}>
                              {ft}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div className="col-span-12 sm:col-span-2 flex items-center justify-end gap-2">
                        <label className="inline-flex items-center gap-1 text-[11px] text-slate-600 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={row.required}
                            onChange={(e) =>
                              updateFieldRow(idx, { required: e.target.checked })
                            }
                            className="rounded border-slate-300 text-indigo-600"
                          />
                          {t('tplFieldReqCol')}
                        </label>
                        {fields.length > 1 && (
                          <button
                            type="button"
                            onClick={() =>
                              setFields((prev) => prev.filter((_, i) => i !== idx))
                            }
                            className="p-1 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-50 cursor-pointer"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                      <input
                        type="text"
                        value={row.description}
                        onChange={(e) =>
                          updateFieldRow(idx, { description: e.target.value })
                        }
                        placeholder={t('tplFieldDescCol')}
                        className="sm:col-span-2 h-7.5 px-2.5 rounded-md border border-slate-200 bg-white text-[11px] text-slate-600 focus:outline-none focus:border-indigo-500"
                      />
                      <input
                        type="text"
                        value={row.example}
                        onChange={(e) => updateFieldRow(idx, { example: e.target.value })}
                        placeholder={t('tplFieldExampleCol')}
                        className="h-7.5 px-2.5 rounded-md border border-slate-200 bg-white text-[11px] text-slate-600 focus:outline-none focus:border-indigo-500"
                      />
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* 底部操作栏 */}
            <div className="pt-3 border-t border-slate-200 flex items-center justify-between gap-3">
              <div>
                {selectedTemplate && !selectedTemplate.is_builtin && (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void handleDelete()}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition cursor-pointer disabled:opacity-50"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                    {t('tplDeleteBtn')}
                  </button>
                )}
              </div>

              <button
                type="button"
                disabled={saving}
                onClick={() => void handleSave()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition cursor-pointer disabled:opacity-50"
              >
                {saving ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                {t('tplSaveBtn')}
              </button>
            </div>
          </div>
        </div>
      </div>
    </main>
  );
}

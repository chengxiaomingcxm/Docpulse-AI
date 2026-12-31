import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useI18n } from '../../i18n';
import { evaluateValidationRules } from '../../lib/validator';
import type {
  DocumentDetail,
  ExportFormat,
  ExtractedFieldItem,
  QACitationItem,
  ReviewAction,
  ReviewFieldPatch,
  SelectableProvider,
  TableColumnDef,
} from '../../types';

export interface ReviewExceptionItem {
  id: string;
  category: 'validation' | 'missing' | 'low_conf';
  severity: 'error' | 'warning';
  fieldKey: string;
  rowIndex?: number;
  columnKey?: string;
  title: string;
  detail: string;
}

export interface LiveDiffItem {
  key: string;
  label: string;
  page: number;
  oldValue: string;
  newValue: string;
  confidence: number;
}

export interface FieldSchemaMeta {
  required?: boolean;
  description?: string;
  columns?: TableColumnDef[];
}

export const LOW_CONF_THRESHOLD = 0.8;

export function toStr(val: unknown): string {
  if (val === null || val === undefined) return '';
  if (Array.isArray(val)) return `${val.length} line item(s)`;
  return String(val);
}

export function normalizeComparable(val: unknown): string {
  if (Array.isArray(val)) {
    const cleaned = val.map((row) => {
      if (row && typeof row === 'object') {
        const out: Record<string, string> = {};
        for (const k of Object.keys(row as Record<string, unknown>).sort()) {
          if (!k.startsWith('_')) {
            out[k] = String((row as Record<string, unknown>)[k] ?? '').trim();
          }
        }
        return out;
      }
      return String(row ?? '').trim();
    });
    return JSON.stringify(cleaned);
  }
  if (val === null || val === undefined) return '';
  return String(val).trim();
}

interface UseWorkbenchReviewParams {
  document: DocumentDetail;
  reExtracting: boolean;
  savingReview: boolean;
  exporting: boolean;
  onSubmitReview: (payload: {
    fields: ReviewFieldPatch[];
    action: ReviewAction;
    reviewer_note: string;
  }) => Promise<boolean | undefined>;
  onExportDocument: (format: ExportFormat, allowDraft?: boolean) => Promise<void>;
}

/**
 * 工作台人工校对状态与交互编排 Hook：
 * 集中管理字段草稿状态、实时业务规则校验、异常清单、Diff 统计、跨面板 Ref 联动与快捷键。
 */
export function useWorkbenchReview({
  document,
  reExtracting,
  savingReview,
  exporting,
  onSubmitReview,
  onExportDocument,
}: UseWorkbenchReviewParams) {
  const { locale, localizeFieldLabel } = useI18n();

  const aiFieldsMap = useMemo(() => {
    const map: Record<string, ExtractedFieldItem> = {};
    for (const item of document.extraction?.ai_fields ?? []) {
      map[item.key] = item;
    }
    return map;
  }, [document.extraction?.ai_fields]);

  const serverFields = useMemo(
    () =>
      document.extraction?.reviewed_fields ??
      document.extraction?.ai_fields ??
      [],
    [document.extraction]
  );

  const [fields, setFields] = useState<ExtractedFieldItem[]>(serverFields);
  const [reviewerNote, setReviewerNote] = useState<string>(
    document.extraction?.reviewer_note ?? ''
  );
  const [activeFieldKey, setActiveFieldKey] = useState<string | null>(
    serverFields[0]?.key ?? null
  );
  const [selectionNonce, setSelectionNonce] = useState(0);
  const [activeCitation, setActiveCitation] = useState<QACitationItem | null>(null);
  const [citationNonce, setCitationNonce] = useState(0);
  const [onlyLowConf, setOnlyLowConf] = useState(false);
  const [rightTab, setRightTab] = useState<'fields' | 'diff' | 'ask'>('fields');
  const [mobileTab, setMobileTab] = useState<'canvas' | 'form'>('canvas');
  const [targetProvider, setTargetProvider] = useState<SelectableProvider>(
    (document.provider as SelectableProvider) || 'auto'
  );
  const [dirty, setDirty] = useState(false);

  const fieldRowRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const inputRefs = useRef<Record<string, HTMLInputElement | HTMLTextAreaElement | null>>({});
  const tableCellRefs = useRef<Record<string, HTMLInputElement | null>>({});

  const failed = document.status === 'failed';
  const isLocked = document.status === 'approved';
  const canEdit = !isLocked && !failed;

  useEffect(() => {
    setFields(serverFields);
    setReviewerNote(document.extraction?.reviewer_note ?? '');
    setDirty(false);
    setTargetProvider((document.provider as SelectableProvider) || 'auto');
  }, [
    document.id,
    document.updated_at,
    document.provider,
    document.extraction?.reviewer_note,
    serverFields,
  ]);

  useEffect(() => {
    const firstFlagged = serverFields.find(
      (f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed
    );
    const fallback = serverFields[0];
    setActiveFieldKey(firstFlagged?.key ?? fallback?.key ?? null);
    setSelectionNonce((n) => n + 1);
    setActiveCitation(null);
  }, [document.id]);

  const liveFields = useMemo(() => {
    return fields.map((f) => {
      const aiNorm = normalizeComparable(aiFieldsMap[f.key]?.value);
      const curNorm = normalizeComparable(f.value);
      return {
        ...f,
        modified: curNorm !== aiNorm,
      };
    });
  }, [fields, aiFieldsMap]);

  const liveValidations = useMemo(
    () => evaluateValidationRules(document.template?.validation_rules, liveFields),
    [document.template?.validation_rules, liveFields]
  );

  const failedValidations = useMemo(
    () => liveValidations.filter((v) => !v.passed),
    [liveValidations]
  );

  const validationErrorKeys = useMemo(() => {
    const set = new Set<string>();
    for (const v of failedValidations) {
      for (const k of v.involved_keys) set.add(k);
    }
    return set;
  }, [failedValidations]);

  const tableCellIssuesMap = useMemo(() => {
    const map: Record<string, 'missing' | 'invalid'> = {};
    for (const v of failedValidations) {
      if (v.type !== 'table_sum' || !v.row_issues?.length) continue;
      const tableKey = v.involved_keys[0];
      if (!tableKey) continue;
      for (const ri of v.row_issues) {
        map[`${tableKey}:${ri.row_index}:${ri.column_key}`] = ri.reason;
      }
    }
    return map;
  }, [failedValidations]);

  const schemaMap = useMemo(() => {
    const map: Record<string, FieldSchemaMeta> = {};
    for (const item of document.template?.fields_schema ?? []) {
      map[item.key] = {
        required: item.required,
        description: item.description,
        columns: item.columns,
      };
    }
    return map;
  }, [document.template]);

  const exceptionItems = useMemo<ReviewExceptionItem[]>(() => {
    const items: ReviewExceptionItem[] = [];

    for (const vr of failedValidations) {
      const targetKey = vr.involved_keys[0] ?? liveFields[0]?.key ?? '';
      if (vr.type === 'table_sum' && vr.row_issues && vr.row_issues.length > 0) {
        for (const ri of vr.row_issues) {
          const reasonZh =
            ri.reason === 'missing'
              ? `第 ${ri.row_index} 行金额缺失`
              : `第 ${ri.row_index} 行格式无效（"${ri.raw_value}"）`;
          const reasonEn =
            ri.reason === 'missing'
              ? `Row ${ri.row_index} amount missing`
              : `Row ${ri.row_index} invalid format ("${ri.raw_value}")`;
          items.push({
            id: `val:${vr.rule_id}:r${ri.row_index}:${ri.column_key}`,
            category: 'validation',
            severity: vr.severity === 'warning' ? 'warning' : 'error',
            fieldKey: targetKey,
            rowIndex: ri.row_index,
            columnKey: ri.column_key,
            title:
              locale === 'zh'
                ? `${vr.name_zh} · 第 ${ri.row_index} 行`
                : `${vr.name_en} · Row ${ri.row_index}`,
            detail: locale === 'zh' ? reasonZh : reasonEn,
          });
        }
      } else {
        items.push({
          id: `val:${vr.rule_id}`,
          category: 'validation',
          severity: vr.severity === 'warning' ? 'warning' : 'error',
          fieldKey: targetKey,
          title: locale === 'zh' ? vr.name_zh : vr.name_en,
          detail: locale === 'zh' ? vr.message_zh : vr.message_en,
        });
      }
    }

    const missingFieldKeys = new Set<string>();
    for (const f of liveFields) {
      const meta = schemaMap[f.key];
      const isTable = f.field_type === 'table';
      const rows = Array.isArray(f.value) ? (f.value as Record<string, unknown>[]) : [];
      const isEmpty = isTable ? rows.length === 0 : String(f.value ?? '').trim() === '';
      const isUnrecognized = isEmpty && f.confidence === 0;
      const isMissingRequired = isEmpty && Boolean(meta?.required);
      const label = localizeFieldLabel(f.key, f.label);

      if (isMissingRequired || (isUnrecognized && !f.reviewed)) {
        missingFieldKeys.add(f.key);
        items.push({
          id: `missing:${f.key}`,
          category: 'missing',
          severity: isMissingRequired ? 'error' : 'warning',
          fieldKey: f.key,
          title: label,
          detail:
            locale === 'zh'
              ? isMissingRequired
                ? isTable
                  ? '必填明细表为空，请至少补充一条明细'
                  : '必填字段为空，补充后方可批准'
                : '未识别到该字段，请对照左侧原文补录'
              : isMissingRequired
                ? isTable
                  ? 'Required line items table is empty'
                  : 'Required field is empty — must be filled before approval'
                : 'Not detected — please enter from source document',
        });
      }

      if (isTable && rows.length > 0 && meta?.columns?.length) {
        const reqCols = meta.columns.filter((c) => Boolean(c.required));
        if (reqCols.length > 0) {
          rows.forEach((row, idx) => {
            const rowIndex = idx + 1;
            for (const col of reqCols) {
              const cellVal = row?.[col.key];
              if (cellVal === null || cellVal === undefined || String(cellVal).trim() === '') {
                items.push({
                  id: `missing:${f.key}:r${rowIndex}:${col.key}`,
                  category: 'missing',
                  severity: 'error',
                  fieldKey: f.key,
                  rowIndex,
                  columnKey: col.key,
                  title:
                    locale === 'zh'
                      ? `${label} · 第 ${rowIndex} 行`
                      : `${label} · Row ${rowIndex}`,
                  detail:
                    locale === 'zh'
                      ? `必填列「${col.label}」缺失`
                      : `Required column "${col.label}" is empty`,
                });
              }
            }
          });
        }
      }
    }

    for (const f of liveFields) {
      if (f.confidence < LOW_CONF_THRESHOLD && !f.reviewed && !missingFieldKeys.has(f.key)) {
        const label = localizeFieldLabel(f.key, f.label);
        const pct = Math.round(f.confidence * 100);
        items.push({
          id: `low:${f.key}`,
          category: 'low_conf',
          severity: 'warning',
          fieldKey: f.key,
          title: label,
          detail:
            locale === 'zh'
              ? `识别置信度 ${pct}%（当前值：${toStr(f.value) || '空'}），点击核对原文`
              : `Low confidence ${pct}% (value: ${toStr(f.value) || 'empty'}) — click to verify`,
        });
      }
    }

    return items;
  }, [failedValidations, liveFields, schemaMap, locale, localizeFieldLabel]);

  const blockingExceptions = useMemo(
    () => exceptionItems.filter((item) => item.severity === 'error'),
    [exceptionItems]
  );

  const liveDiffs = useMemo<LiveDiffItem[]>(() => {
    return liveFields
      .filter((f) => f.modified)
      .map((f) => ({
        key: f.key,
        label: localizeFieldLabel(f.key, f.label),
        page: f.page,
        oldValue: toStr(aiFieldsMap[f.key]?.value),
        newValue: toStr(f.value),
        confidence: f.confidence,
      }));
  }, [liveFields, aiFieldsMap, localizeFieldLabel]);

  const totalCount = liveFields.length;
  const editedCount = liveDiffs.length;
  const reviewedCount = useMemo(
    () => liveFields.filter((f) => f.reviewed).length,
    [liveFields]
  );
  const liveAccuracyPct = useMemo(() => {
    if (totalCount === 0) return 100;
    return Math.round(((totalCount - editedCount) / totalCount) * 1000) / 10;
  }, [totalCount, editedCount]);

  const lowConfCount = useMemo(
    () => liveFields.filter((f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed).length,
    [liveFields]
  );

  const groundedCount = useMemo(
    () => liveFields.filter((f) => f.bbox !== null).length,
    [liveFields]
  );

  const registerFieldRowRef = useCallback((fieldKey: string, el: HTMLDivElement | null) => {
    fieldRowRefs.current[fieldKey] = el;
  }, []);

  const registerInputRef = useCallback(
    (fieldKey: string, el: HTMLInputElement | HTMLTextAreaElement | null) => {
      inputRefs.current[fieldKey] = el;
    },
    []
  );

  const registerTableCellRef = useCallback((cellKey: string, el: HTMLInputElement | null) => {
    tableCellRefs.current[cellKey] = el;
  }, []);

  const handleSelectField = useCallback(
    (fieldKey: string, source: 'canvas' | 'form', shouldFocusInput = false) => {
      setActiveCitation(null);
      setActiveFieldKey(fieldKey);
      if (source === 'form') {
        setSelectionNonce((n) => n + 1);
      } else {
        setRightTab('fields');
        const clicked = liveFields.find((f) => f.key === fieldKey);
        if (onlyLowConf && clicked && clicked.confidence >= LOW_CONF_THRESHOLD) {
          setOnlyLowConf(false);
        }
        window.setTimeout(() => {
          const row = fieldRowRefs.current[fieldKey];
          if (row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const inputEl = inputRefs.current[fieldKey];
          if (inputEl) inputEl.focus({ preventScroll: true });
        }, 40);
      }

      if (shouldFocusInput) {
        window.setTimeout(() => {
          const row = fieldRowRefs.current[fieldKey];
          if (row) row.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const inputEl = inputRefs.current[fieldKey];
          if (inputEl) {
            inputEl.focus({ preventScroll: true });
            if ('select' in inputEl) inputEl.select();
          }
        }, 40);
      }
    },
    [liveFields, onlyLowConf]
  );

  const handleFocusCitation = useCallback((citation: QACitationItem) => {
    setActiveCitation(citation);
    setCitationNonce((n) => n + 1);
  }, []);

  const handleFocusException = useCallback(
    (item: ReviewExceptionItem) => {
      setRightTab('fields');
      if (onlyLowConf) {
        setOnlyLowConf(false);
      }

      if (item.rowIndex !== undefined && item.columnKey) {
        const targetField = liveFields.find((f) => f.key === item.fieldKey);
        const rows = Array.isArray(targetField?.value)
          ? (targetField.value as Record<string, unknown>[])
          : [];
        const row = rows[item.rowIndex - 1];
        const rowBbox =
          row && Array.isArray(row._bbox)
            ? (row._bbox as [number, number, number, number])
            : null;
        const rowPage =
          row && typeof row._page === 'number'
            ? row._page
            : targetField?.page ?? 1;

        setActiveFieldKey(item.fieldKey);
        if (rowBbox) {
          handleFocusCitation({
            index: item.rowIndex,
            page: rowPage,
            quote: String(row?.[item.columnKey] ?? ''),
            bbox: rowBbox,
            label: `${item.title}`,
          });
        } else {
          setSelectionNonce((n) => n + 1);
        }

        window.setTimeout(() => {
          const card = fieldRowRefs.current[item.fieldKey];
          if (card) card.scrollIntoView({ behavior: 'smooth', block: 'center' });
          const cellKey = `${item.fieldKey}:${item.rowIndex}:${item.columnKey}`;
          const cellInput = tableCellRefs.current[cellKey];
          if (cellInput) {
            cellInput.focus({ preventScroll: true });
            cellInput.select();
          }
        }, 50);
        return;
      }

      handleSelectField(item.fieldKey, 'form', true);
    },
    [onlyLowConf, liveFields, handleFocusCitation, handleSelectField]
  );

  const handleAppendReviewerNote = useCallback(
    (noteSnippet: string) => {
      if (!canEdit) return;
      setReviewerNote((prev) => (prev.trim() ? `${prev.trim()}\n${noteSnippet}` : noteSnippet));
      setDirty(true);
    },
    [canEdit]
  );

  const handleReviewerNoteChange = useCallback((nextNote: string) => {
    setReviewerNote(nextNote);
    setDirty(true);
  }, []);

  const handleFieldValueChange = useCallback(
    (fieldKey: string, nextValue: string) => {
      if (!canEdit) return;
      setDirty(true);
      setFields((prev) =>
        prev.map((item) => {
          if (item.key !== fieldKey) return item;
          const isMod =
            normalizeComparable(nextValue) !== normalizeComparable(aiFieldsMap[fieldKey]?.value);
          return {
            ...item,
            value: nextValue,
            modified: isMod,
            reviewed: isMod ? true : item.reviewed,
          };
        })
      );
    },
    [canEdit, aiFieldsMap]
  );

  const handleTableRowsChange = useCallback(
    (fieldKey: string, nextRows: Record<string, unknown>[]) => {
      if (!canEdit) return;
      setDirty(true);
      setFields((prev) =>
        prev.map((item) => {
          if (item.key !== fieldKey) return item;
          const isMod =
            normalizeComparable(nextRows) !== normalizeComparable(aiFieldsMap[fieldKey]?.value);
          return {
            ...item,
            value: nextRows,
            modified: isMod,
            reviewed: isMod ? true : item.reviewed,
          };
        })
      );
    },
    [canEdit, aiFieldsMap]
  );

  const handleToggleReviewed = useCallback(
    (fieldKey: string) => {
      if (!canEdit) return;
      setDirty(true);
      setFields((prev) =>
        prev.map((item) =>
          item.key === fieldKey ? { ...item, reviewed: !item.reviewed } : item
        )
      );
    },
    [canEdit]
  );

  const handleRevertSingleField = useCallback(
    (fieldKey: string) => {
      if (!canEdit) return;
      const aiItem = aiFieldsMap[fieldKey];
      if (!aiItem) return;
      setDirty(true);
      setFields((prev) =>
        prev.map((item) =>
          item.key === fieldKey
            ? { ...item, value: aiItem.value, modified: false }
            : item
        )
      );
    },
    [canEdit, aiFieldsMap]
  );

  const jumpToNextFlagged = useCallback(() => {
    if (liveFields.length === 0) return;
    setRightTab('fields');
    const curIdx = liveFields.findIndex((f) => f.key === activeFieldKey);
    const rotated = [
      ...liveFields.slice(curIdx + 1),
      ...liveFields.slice(0, curIdx + 1),
    ];
    const nextTarget =
      rotated.find((f) => f.confidence < LOW_CONF_THRESHOLD && !f.reviewed) ??
      rotated.find((f) => !f.reviewed) ??
      rotated[0];

    if (nextTarget) {
      if (onlyLowConf && nextTarget.confidence >= LOW_CONF_THRESHOLD) {
        setOnlyLowConf(false);
      }
      handleSelectField(nextTarget.key, 'form', true);
    }
  }, [liveFields, activeFieldKey, onlyLowConf, handleSelectField]);

  const triggerSubmit = useCallback(
    async (action: ReviewAction) => {
      if (failed || reExtracting) return;
      const patches: ReviewFieldPatch[] = liveFields.map((f) => ({
        key: f.key,
        value: f.value,
        reviewed: f.reviewed,
      }));
      return onSubmitReview({
        fields: patches,
        action,
        reviewer_note: reviewerNote,
      });
    },
    [liveFields, reviewerNote, onSubmitReview, failed, reExtracting]
  );

  const exportCurrent = useCallback(
    async (format: ExportFormat) => {
      if (savingReview || reExtracting || exporting) return;
      if (!isLocked && dirty && !(await triggerSubmit('save_draft'))) return;
      await onExportDocument(format, !isLocked);
    },
    [savingReview, reExtracting, exporting, isLocked, dirty, triggerSubmit, onExportDocument]
  );

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && (e.key === 'ArrowDown' || e.key.toLowerCase() === 'n')) {
        e.preventDefault();
        jumpToNextFlagged();
      } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        if (canEdit && !savingReview) {
          void triggerSubmit('save_draft');
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [jumpToNextFlagged, canEdit, savingReview, triggerSubmit]);

  const displayedFields = useMemo(() => {
    if (!onlyLowConf) return liveFields;
    return liveFields.filter((f) => f.confidence < LOW_CONF_THRESHOLD);
  }, [liveFields, onlyLowConf]);

  return {
    aiFieldsMap,
    liveFields,
    displayedFields,
    liveValidations,
    validationErrorKeys,
    tableCellIssuesMap,
    schemaMap,
    exceptionItems,
    blockingExceptions,
    liveDiffs,
    reviewerNote,
    activeFieldKey,
    selectionNonce,
    activeCitation,
    citationNonce,
    onlyLowConf,
    setOnlyLowConf,
    rightTab,
    setRightTab,
    mobileTab,
    setMobileTab,
    targetProvider,
    setTargetProvider,
    dirty,
    failed,
    isLocked,
    canEdit,
    totalCount,
    editedCount,
    reviewedCount,
    liveAccuracyPct,
    lowConfCount,
    groundedCount,
    registerFieldRowRef,
    registerInputRef,
    registerTableCellRef,
    handleSelectField,
    handleFocusCitation,
    handleFocusException,
    handleAppendReviewerNote,
    handleReviewerNoteChange,
    handleFieldValueChange,
    handleTableRowsChange,
    handleToggleReviewed,
    handleRevertSingleField,
    jumpToNextFlagged,
    triggerSubmit,
    exportCurrent,
  };
}

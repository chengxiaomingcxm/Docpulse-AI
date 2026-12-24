import type {
  ExtractedFieldItem,
  ValidationResultItem,
  ValidationRowIssue,
  ValidationRule,
} from '../types';

export type NumberFormat = 'auto' | 'us' | 'eu';
export type AmountParseStatus = 'ok' | 'missing' | 'invalid';

export interface ParsedAmount {
  status: AmountParseStatus;
  value: number | null;
}

const CURRENCY_PREFIX_RE =
  /^(?:(?:RMB|CNY|USD|EUR|GBP|HKD|JPY|SGD|AUD|CAD|CHF)\s*|[¥$€£￥]\s*)+/i;
const CURRENCY_SUFFIX_RE =
  /(?:\s*(?:RMB|CNY|USD|EUR|GBP|HKD|JPY|SGD|AUD|CAD|CHF|元|万元|人民币|[¥$€£￥]))+$/i;
const US_THOUSANDS_INT_RE = /^\d{1,3}(?:,\d{3})+$/;
const US_THOUSANDS_DEC_RE = /^\d{1,3}(?:,\d{3})+\.\d+$/;
const EU_THOUSANDS_INT_RE = /^\d{1,3}(?:\.\d{3})+$/;
const EU_THOUSANDS_DEC_RE = /^\d{1,3}(?:\.\d{3})+,\d+$/;
const EU_SIMPLE_DEC_RE = /^\d+,\d{1,2}$/;
const PLAIN_DEC_RE = /^\d+(?:\.\d+)?$/;

/**
 * 严格解析金额字符串，与后端 validator.py 保持一致：
 * 显式区分有效数字、缺失值（missing）与格式无效（invalid）。
 */
export function parseAmount(
  val: unknown,
  numberFormat: NumberFormat = 'auto'
): ParsedAmount {
  if (val === null || val === undefined) {
    return { status: 'missing', value: null };
  }
  if (typeof val === 'boolean') {
    return { status: 'invalid', value: null };
  }
  if (typeof val === 'number') {
    return Number.isFinite(val)
      ? { status: 'ok', value: val }
      : { status: 'invalid', value: null };
  }

  const text = String(val).trim();
  if (!text) {
    return { status: 'missing', value: null };
  }

  let normalized = text
    .replace(/（/g, '(')
    .replace(/）/g, ')')
    .replace(/\u2212/g, '-')
    .replace(/\u00a0/g, ' ')
    .trim();

  normalized = normalized.replace(CURRENCY_PREFIX_RE, '').trim();
  normalized = normalized.replace(CURRENCY_SUFFIX_RE, '').trim();

  let isNegative = false;
  if (normalized.startsWith('(') || normalized.endsWith(')')) {
    if (!(normalized.startsWith('(') && normalized.endsWith(')'))) {
      return { status: 'invalid', value: null };
    }
    const inner = normalized.slice(1, -1).trim();
    if (!inner) {
      return { status: 'invalid', value: null };
    }
    isNegative = true;
    normalized = inner.replace(CURRENCY_PREFIX_RE, '').trim();
    normalized = normalized.replace(CURRENCY_SUFFIX_RE, '').trim();
  }

  if (normalized.startsWith('-')) {
    if (isNegative) return { status: 'invalid', value: null };
    isNegative = true;
    normalized = normalized.slice(1).trim();
  } else if (normalized.startsWith('+')) {
    if (isNegative) return { status: 'invalid', value: null };
    normalized = normalized.slice(1).trim();
  }

  normalized = normalized.replace(CURRENCY_PREFIX_RE, '').trim();
  normalized = normalized.replace(CURRENCY_SUFFIX_RE, '').trim();

  const compact = normalized.replace(/[\s']/g, '');
  if (!compact || !/^[\d.,]+$/.test(compact)) {
    return { status: 'invalid', value: null };
  }

  const fmt: NumberFormat =
    numberFormat === 'us' || numberFormat === 'eu' ? numberFormat : 'auto';
  const hasComma = compact.includes(',');
  const hasDot = compact.includes('.');

  let numericStr: string | null = null;
  if (hasComma && hasDot) {
    const lastComma = compact.lastIndexOf(',');
    const lastDot = compact.lastIndexOf('.');
    if (lastComma > lastDot) {
      if (fmt === 'us' || !EU_THOUSANDS_DEC_RE.test(compact)) {
        return { status: 'invalid', value: null };
      }
      numericStr = compact.replace(/\./g, '').replace(',', '.');
    } else {
      if (fmt === 'eu' || !US_THOUSANDS_DEC_RE.test(compact)) {
        return { status: 'invalid', value: null };
      }
      numericStr = compact.replace(/,/g, '');
    }
  } else if (hasComma) {
    if (fmt === 'eu') {
      if ((compact.match(/,/g)?.length ?? 0) !== 1 || !/^\d+,\d+$/.test(compact)) {
        return { status: 'invalid', value: null };
      }
      numericStr = compact.replace(',', '.');
    } else if (fmt === 'us') {
      if (!US_THOUSANDS_INT_RE.test(compact)) {
        return { status: 'invalid', value: null };
      }
      numericStr = compact.replace(/,/g, '');
    } else {
      if (US_THOUSANDS_INT_RE.test(compact)) {
        numericStr = compact.replace(/,/g, '');
      } else if (EU_SIMPLE_DEC_RE.test(compact)) {
        numericStr = compact.replace(',', '.');
      } else {
        return { status: 'invalid', value: null };
      }
    }
  } else if (hasDot) {
    const dotCount = compact.match(/\./g)?.length ?? 0;
    if (dotCount > 1) {
      if (fmt === 'us' || !EU_THOUSANDS_INT_RE.test(compact)) {
        return { status: 'invalid', value: null };
      }
      numericStr = compact.replace(/\./g, '');
    } else if (fmt === 'eu' && EU_THOUSANDS_INT_RE.test(compact)) {
      numericStr = compact.replace(/\./g, '');
    } else if (PLAIN_DEC_RE.test(compact)) {
      numericStr = compact;
    } else {
      return { status: 'invalid', value: null };
    }
  } else {
    if (PLAIN_DEC_RE.test(compact)) {
      numericStr = compact;
    } else {
      return { status: 'invalid', value: null };
    }
  }

  const parsed = Number(numericStr);
  if (!Number.isFinite(parsed)) {
    return { status: 'invalid', value: null };
  }
  return { status: 'ok', value: isNegative ? -parsed : parsed };
}

function parseDate(val: unknown): Date | null {
  if (!val) return null;
  const m = String(val).match(/(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Number.isNaN(d.getTime()) ? null : d;
}

function fieldDisplayName(byKey: Record<string, ExtractedFieldItem>, key: string): string {
  const label = byKey[key]?.label?.trim();
  return label || key;
}

/**
 * 与后端 validator.py 保持一致的前端实时业务规则校验器：
 * 用户修改任意金额、明细行或日期时毫秒级触发勾稽校验更新，无需等待保存。
 */
export function evaluateValidationRules(
  rules: ValidationRule[] | undefined,
  fields: ExtractedFieldItem[]
): ValidationResultItem[] {
  if (!rules || rules.length === 0 || fields.length === 0) return [];

  const byKey: Record<string, ExtractedFieldItem> = {};
  for (const f of fields) {
    byKey[f.key] = f;
  }

  const results: ValidationResultItem[] = [];

  for (let i = 0; i < rules.length; i++) {
    const rule: ValidationRule = rules[i];
    if (!rule || !rule.type) continue;
    const ruleId = rule.id || `rule_${i + 1}`;
    const severity = rule.severity || 'error';
    const nameZh = rule.name_zh || ruleId;
    const nameEn = rule.name_en || ruleId;
    const numberFormat: NumberFormat = rule.number_format ?? 'auto';

    if (rule.type === 'bol') {
      const key = rule.field_key ?? '';
      const val = String(byKey[key]?.value ?? '').trim();
      const involved = [key];
      let passed = !!val;
      if (key === 'container_numbers') {
        involved.push('container_count');
        const raw = String(byKey.container_count?.value ?? '').trim().toUpperCase();
        const ids = (val.toUpperCase().match(/(?<![A-Z0-9])[A-Z]{4}[ -]?\d{7}(?![A-Z0-9])/g) ?? [])
          .map(id => id.replace(/[ -]/g, ''));
        const count = Number(raw.replace(/(?:CONTAINERS?|柜)\.?$/, '').replace(/,/g, '').trim());
        passed = raw ? ids.length === count && new Set(ids).size === count : !val;
      } else if (key !== 'bl_number') {
        const match = /^(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*([A-Z.³3\u4e00-\u9fff ]*)$/.exec(val.toUpperCase());
        const suffix = match?.[3].replace(/[. ]/g, '') ?? '';
        const aliases = rule.aliases ?? {};
        const validUnit = key === 'volume_cbm' ? /^(CBM|M3|M³|CUM|CUBICMETERS|CUBICMETRES|立方米)$/.test(suffix)
          : key === 'gross_weight_kg' ? /^(KGS?|KILOGRAMS?|千克|公斤|MT|T|TONS?|TONNES?|METRICTONS|吨)$/.test(suffix)
          : key === 'container_count' ? /^(CONTAINERS?|柜)$/.test(suffix) : !!aliases[suffix];
        passed = !val || (!!match && (!suffix || validUnit) && (!key.endsWith('_count') || !/[1-9]/.test(match[2] ?? '')));
        if (key === 'package_count') {
          involved.push('package_unit');
          const unit = String(byKey.package_unit?.value ?? '').trim().toUpperCase().replace(/\.+$/, '');
          if (unit && suffix && (aliases[unit] ?? unit) !== aliases[suffix]) passed = false;
        }
      }
      results.push({rule_id: ruleId, type: rule.type, severity, passed, involved_keys: involved,
        name_zh: nameZh, name_en: nameEn, delta: null, row_issues: [],
        message_zh: passed ? '通过' : nameZh, message_en: passed ? 'OK' : nameEn});
    } else if (rule.type === 'math_sum') {
      const leftKeys = rule.left_keys ?? [];
      const rightKey = rule.right_key ?? '';
      const tolerance = rule.tolerance ?? 0.02;
      const involved = [...leftKeys, rightKey].filter(Boolean);
      if (involved.length === 0) continue;

      const parsedItems = involved.map((k) => {
        const raw = byKey[k]?.value;
        const parsed = parseAmount(raw, numberFormat);
        return { key: k, raw, ...parsed };
      });

      if (parsedItems.every((item) => item.status === 'missing')) {
        continue;
      }

      const missingKeys = parsedItems
        .filter((item) => item.status === 'missing')
        .map((item) => item.key);
      const invalidItems = parsedItems
        .filter((item) => item.status === 'invalid')
        .map((item) => ({ key: item.key, raw: String(item.raw ?? '') }));

      if (missingKeys.length > 0 || invalidItems.length > 0) {
        const zhParts: string[] = [];
        const enParts: string[] = [];
        if (missingKeys.length > 0) {
          const zhLabels = missingKeys.map((k) => fieldDisplayName(byKey, k)).join('、');
          zhParts.push(`金额缺失（${zhLabels}）`);
          enParts.push(`missing amount (${missingKeys.join(', ')})`);
        }
        if (invalidItems.length > 0) {
          const zhInv = invalidItems
            .map((it) => `${fieldDisplayName(byKey, it.key)}="${it.raw}"`)
            .join('、');
          const enInv = invalidItems.map((it) => `${it.key}="${it.raw}"`).join(', ');
          zhParts.push(`金额格式无效（${zhInv}）`);
          enParts.push(`invalid amount format (${enInv})`);
        }
        const issueCode =
          missingKeys.length > 0 && invalidItems.length > 0
            ? 'missing_and_invalid'
            : missingKeys.length > 0
              ? 'missing_value'
              : 'invalid_format';

        results.push({
          rule_id: ruleId,
          type: rule.type,
          name_zh: nameZh,
          name_en: nameEn,
          passed: false,
          severity,
          involved_keys: involved,
          delta: null,
          issue_code: issueCode,
          row_issues: [],
          message_zh: `金额勾稽无法完成：${zhParts.join('；')}`,
          message_en: `Math check failed: ${enParts.join('; ')}`,
        });
        continue;
      }

      const leftVals = parsedItems
        .slice(0, leftKeys.length)
        .map((item) => item.value as number);
      const rightVal = parsedItems[parsedItems.length - 1].value as number;

      const leftSum = Math.round(leftVals.reduce((a, b) => a + b, 0) * 100) / 100;
      const rightNum = Math.round(rightVal * 100) / 100;
      const delta = Math.round((leftSum - rightNum) * 100) / 100;
      const passed = Math.abs(delta) <= tolerance;
      const exprLeft = leftVals.map((v) => v.toFixed(2)).join(' + ');
      const signDelta = delta > 0 ? `+${delta.toFixed(2)}` : delta.toFixed(2);

      results.push({
        rule_id: ruleId,
        type: rule.type,
        name_zh: nameZh,
        name_en: nameEn,
        passed,
        severity,
        involved_keys: involved,
        delta: passed ? null : signDelta,
        issue_code: passed ? null : 'sum_mismatch',
        row_issues: [],
        message_zh: passed
          ? `勾稽通过：${exprLeft} = ${rightNum.toFixed(2)}`
          : `财务勾稽异常：${exprLeft} = ${leftSum.toFixed(2)} ≠ ${rightNum.toFixed(2)}（差额 ${signDelta}）`,
        message_en: passed
          ? `Balanced: ${exprLeft} = ${rightNum.toFixed(2)}`
          : `Math mismatch: ${exprLeft} = ${leftSum.toFixed(2)} ≠ ${rightNum.toFixed(2)} (delta ${signDelta})`,
      });
    } else if (rule.type === 'table_sum') {
      const tableKey = rule.table_key ?? '';
      const colKey = rule.column_key ?? '';
      const targetKey = rule.target_key ?? '';
      const tolerance = rule.tolerance ?? 0.02;
      const involved = [tableKey, targetKey].filter(Boolean);

      const rawRows = byKey[tableKey]?.value;
      const targetRaw = byKey[targetKey]?.value;
      const targetParsed = parseAmount(targetRaw, numberFormat);
      const hasRows = Array.isArray(rawRows) && rawRows.length > 0;

      if (!hasRows && targetParsed.status === 'missing') continue;

      if (!hasRows) {
        results.push({
          rule_id: ruleId,
          type: rule.type,
          name_zh: nameZh,
          name_en: nameEn,
          passed: false,
          severity,
          involved_keys: involved,
          delta: null,
          issue_code: 'missing_value',
          row_issues: [],
          message_zh: `明细校验失败：${fieldDisplayName(byKey, tableKey)}为空，无法与${fieldDisplayName(byKey, targetKey)}勾稽`,
          message_en: `Line items check failed: ${tableKey} is empty and cannot reconcile with ${targetKey}`,
        });
        continue;
      }

      const rowNums: number[] = [];
      const missingRows: number[] = [];
      const invalidRows: Array<{ rowIndex: number; raw: string }> = [];
      const rowIssues: ValidationRowIssue[] = [];

      rawRows.forEach((row, idx) => {
        const rowIndex = idx + 1;
        if (!row || typeof row !== 'object') {
          invalidRows.push({ rowIndex, raw: String(row) });
          rowIssues.push({
            row_index: rowIndex,
            column_key: colKey,
            reason: 'invalid',
            raw_value: String(row),
          });
          return;
        }
        const cellRaw = (row as Record<string, unknown>)[colKey];
        const parsed = parseAmount(cellRaw, numberFormat);
        if (parsed.status === 'ok' && parsed.value !== null) {
          rowNums.push(parsed.value);
        } else if (parsed.status === 'missing') {
          missingRows.push(rowIndex);
          rowIssues.push({
            row_index: rowIndex,
            column_key: colKey,
            reason: 'missing',
            raw_value: '',
          });
        } else {
          invalidRows.push({ rowIndex, raw: String(cellRaw ?? '') });
          rowIssues.push({
            row_index: rowIndex,
            column_key: colKey,
            reason: 'invalid',
            raw_value: String(cellRaw ?? ''),
          });
        }
      });

      if (missingRows.length > 0 || invalidRows.length > 0 || targetParsed.status !== 'ok') {
        const zhParts: string[] = [];
        const enParts: string[] = [];
        if (missingRows.length > 0) {
          zhParts.push(`${missingRows.map((r) => `第 ${r} 行`).join('、')}金额缺失`);
          enParts.push(`missing amount at ${missingRows.map((r) => `row ${r}`).join(', ')}`);
        }
        if (invalidRows.length > 0) {
          zhParts.push(
            `${invalidRows.map((r) => `第 ${r.rowIndex} 行（"${r.raw}"）`).join('、')}格式无效`
          );
          enParts.push(
            `invalid format at ${invalidRows.map((r) => `row ${r.rowIndex} ("${r.raw}")`).join(', ')}`
          );
        }
        if (targetParsed.status === 'missing') {
          zhParts.push(`汇总字段「${fieldDisplayName(byKey, targetKey)}」金额缺失`);
          enParts.push(`target field ${targetKey} is missing`);
        } else if (targetParsed.status === 'invalid') {
          zhParts.push(
            `汇总字段「${fieldDisplayName(byKey, targetKey)}」格式无效（"${String(targetRaw ?? '')}"）`
          );
          enParts.push(
            `target field ${targetKey} has invalid format ("${String(targetRaw ?? '')}")`
          );
        }

        const hasMissing = missingRows.length > 0 || targetParsed.status === 'missing';
        const hasInvalid = invalidRows.length > 0 || targetParsed.status === 'invalid';
        const issueCode =
          hasMissing && hasInvalid
            ? 'missing_and_invalid'
            : hasMissing
              ? 'missing_value'
              : 'invalid_format';

        results.push({
          rule_id: ruleId,
          type: rule.type,
          name_zh: nameZh,
          name_en: nameEn,
          passed: false,
          severity,
          involved_keys: involved,
          delta: null,
          issue_code: issueCode,
          row_issues: rowIssues,
          message_zh: `明细校验失败：${zhParts.join('；')}`,
          message_en: `Line items validation failed: ${enParts.join('; ')}`,
        });
        continue;
      }

      const rowsSum = Math.round(rowNums.reduce((a, b) => a + b, 0) * 100) / 100;
      const targetNum = Math.round((targetParsed.value as number) * 100) / 100;
      const delta = Math.round((rowsSum - targetNum) * 100) / 100;
      const passed = Math.abs(delta) <= tolerance;
      const signDelta = delta > 0 ? `+${delta.toFixed(2)}` : delta.toFixed(2);

      results.push({
        rule_id: ruleId,
        type: rule.type,
        name_zh: nameZh,
        name_en: nameEn,
        passed,
        severity,
        involved_keys: involved,
        delta: passed ? null : signDelta,
        issue_code: passed ? null : 'sum_mismatch',
        row_issues: [],
        message_zh: passed
          ? `明细汇总一致：${rowNums.length} 行明细合计 ${rowsSum.toFixed(2)} = ${targetNum.toFixed(2)}`
          : `明细汇总偏差：${rowNums.length} 行合计 ${rowsSum.toFixed(2)} ≠ 汇总额 ${targetNum.toFixed(2)}（差额 ${signDelta}）`,
        message_en: passed
          ? `Line items sum matched: ${rowNums.length} rows = ${rowsSum.toFixed(2)}`
          : `Line items mismatch: ${rowNums.length} rows sum to ${rowsSum.toFixed(2)} ≠ ${targetNum.toFixed(2)} (delta ${signDelta})`,
      });
    } else if (rule.type === 'date_order') {
      const startKey = rule.start_key ?? '';
      const endKey = rule.end_key ?? '';
      const involved = [startKey, endKey].filter(Boolean);

      const startDt = parseDate(byKey[startKey]?.value);
      const endDt = parseDate(byKey[endKey]?.value);
      if (!startDt || !endDt) continue;

      const daysDiff = Math.round(
        (endDt.getTime() - startDt.getTime()) / (1000 * 60 * 60 * 24)
      );
      const passed = daysDiff >= 0;
      const sStr = String(byKey[startKey]?.value ?? '');
      const eStr = String(byKey[endKey]?.value ?? '');

      results.push({
        rule_id: ruleId,
        type: rule.type,
        name_zh: nameZh,
        name_en: nameEn,
        passed,
        severity,
        involved_keys: involved,
        delta: passed ? null : `${days_diff_str(daysDiff)}`,
        issue_code: passed ? null : 'date_order_invalid',
        row_issues: [],
        message_zh: passed
          ? `日期逻辑正常：${eStr} 晚于 ${sStr}（周期 ${daysDiff} 天）`
          : `日期顺序异常：截止日 ${eStr} 早于生效日 ${sStr}`,
        message_en: passed
          ? `Date order valid: ${eStr} is ${daysDiff} days after ${sStr}`
          : `Invalid date order: ${eStr} is earlier than ${sStr}`,
      });
    } else if (rule.type === 'regex') {
      const fieldKey = rule.field_key ?? '';
      const pattern = rule.pattern ?? '';
      if (!fieldKey || !pattern) continue;
      const val = String(byKey[fieldKey]?.value ?? '').trim();
      if (!val) continue;
      let passed = true;
      try {
        passed = new RegExp(pattern).test(val);
      } catch {
        passed = true;
      }
      results.push({
        rule_id: ruleId,
        type: rule.type,
        name_zh: nameZh,
        name_en: nameEn,
        passed,
        severity,
        involved_keys: [fieldKey],
        delta: null,
        issue_code: passed ? null : 'regex_mismatch',
        row_issues: [],
        message_zh: passed ? `格式校验通过：${val}` : `格式不符合预期规范：${val}`,
        message_en: passed ? `Format valid: {val}`.replace('{val}', val) : `Format check failed: ${val}`,
      });
    }
  }

  return results;
}

function days_diff_str(daysDiff: number): string {
  return `${daysDiff}d`;
}

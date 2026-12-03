import type {
  ExtractedFieldItem,
  ValidationResultItem,
  ValidationRule,
} from '../types';

function parseNum(val: unknown): number | null {
  if (val === null || val === undefined || val === '') return null;
  if (typeof val === 'number') return Number.isFinite(val) ? val : null;
  const cleaned = String(val).replace(/[¥$€£,\s]/g, '');
  const m = cleaned.match(/-?\d+(?:\.\d+)?/);
  if (!m) return null;
  const n = Number(m[0]);
  return Number.isFinite(n) ? n : null;
}

function parseDate(val: unknown): Date | null {
  if (!val) return null;
  const m = String(val).match(/(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})/);
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return Number.isNaN(d.getTime()) ? null : d;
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

    if (rule.type === 'math_sum') {
      const leftKeys = rule.left_keys ?? [];
      const rightKey = rule.right_key ?? '';
      const tolerance = rule.tolerance ?? 0.02;
      const involved = [...leftKeys, rightKey].filter(Boolean);

      const leftVals = leftKeys.map((k) => parseNum(byKey[k]?.value));
      const rightVal = parseNum(byKey[rightKey]?.value);
      if (leftVals.some((v) => v === null) || rightVal === null) continue;

      const nums = leftVals as number[];
      const leftSum = Math.round(nums.reduce((a, b) => a + b, 0) * 100) / 100;
      const rightNum = Math.round(rightVal * 100) / 100;
      const delta = Math.round((leftSum - rightNum) * 100) / 100;
      const passed = Math.abs(delta) <= tolerance;
      const exprLeft = nums.map((v) => v.toFixed(2)).join(' + ');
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
      const targetVal = parseNum(byKey[targetKey]?.value);
      if (!Array.isArray(rawRows) || rawRows.length === 0 || targetVal === null) continue;

      const rowNums: number[] = [];
      for (const row of rawRows) {
        if (row && typeof row === 'object') {
          const n = parseNum((row as Record<string, unknown>)[colKey]);
          if (n !== null) rowNums.push(n);
        }
      }
      if (rowNums.length === 0) continue;

      const rowsSum = Math.round(rowNums.reduce((a, b) => a + b, 0) * 100) / 100;
      const targetNum = Math.round(targetVal * 100) / 100;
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
        delta: passed ? null : `${daysDiff}d`,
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
        message_zh: passed ? `格式校验通过：${val}` : `格式不符合预期规范：${val}`,
        message_en: passed ? `Format valid: ${val}` : `Format check failed: ${val}`,
      });
    }
  }

  return results;
}

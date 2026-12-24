import { describe, expect, it } from 'vitest';

import { evaluateValidationRules } from './validator';
import type { ExtractedFieldItem, ValidationRule } from '../types';

function field(
  key: string,
  value: ExtractedFieldItem['value']
): ExtractedFieldItem {
  return {
    key,
    label: key,
    field_type: 'text',
    value,
    confidence: 1,
    page: 1,
    bbox: null,
    reviewed: false,
    modified: false,
  };
}

const invoiceFields: ExtractedFieldItem[] = [
  field('subtotal', '1000.00'),
  field('tax_amount', '240.00'),
  field('total_amount', '1240.00'),
];

const mathRule: ValidationRule = {
  id: 'invoice_math_total',
  type: 'math_sum',
  name_zh: '金额勾稽',
  name_en: 'Invoice math',
  left_keys: ['subtotal', 'tax_amount'],
  right_key: 'total_amount',
};

describe('math_sum', () => {
  it('passes when the components add up', () => {
    const [result] = evaluateValidationRules([mathRule], invoiceFields);

    expect(result.rule_id).toBe('invoice_math_total');
    expect(result.passed).toBe(true);
    expect(result.delta).toBeNull();
    expect(result.message_en).toContain('Balanced');
  });

  it('reports a signed delta when the total is wrong', () => {
    const fields = [
      field('subtotal', '1000.00'),
      field('tax_amount', '240.00'),
      field('total_amount', '1300.00'),
    ];

    const [result] = evaluateValidationRules([mathRule], fields);

    expect(result.passed).toBe(false);
    expect(result.delta).toBe('-60.00');
    expect(result.message_en).toContain('Math mismatch');
  });

  it('parses currency symbols and thousands separators', () => {
    const fields = [
      field('subtotal', '¥1,000.00'),
      field('tax_amount', '$240.00'),
      field('total_amount', '1,240.00'),
    ];

    const [result] = evaluateValidationRules([mathRule], fields);

    expect(result.passed).toBe(true);
  });

  it('honours a custom tolerance', () => {
    const fields = [
      field('subtotal', '1000.00'),
      field('tax_amount', '240.30'),
      field('total_amount', '1240.00'),
    ];

    const strict = evaluateValidationRules([mathRule], fields)[0];
    const loose = evaluateValidationRules([{ ...mathRule, tolerance: 0.5 }], fields)[0];

    expect(strict.passed).toBe(false);
    expect(loose.passed).toBe(true);
  });

  it('fails with invalid_format when a value cannot be parsed', () => {
    const fields = [
      field('subtotal', 'N/A'),
      field('tax_amount', '240.00'),
      field('total_amount', '1240.00'),
    ];

    const [result] = evaluateValidationRules([mathRule], fields);
    expect(result.passed).toBe(false);
    expect(result.issue_code).toBe('invalid_format');
    expect(result.message_en).toContain('invalid amount format');
  });

  it('parses accounting parentheses negatives and European decimals', () => {
    const fields = [
      field('subtotal', '(1.000,00)'),
      field('tax_amount', '(60,00)'),
      field('total_amount', '-1.060,00'),
    ];

    const [result] = evaluateValidationRules([mathRule], fields);
    expect(result.passed).toBe(true);
  });
});

describe('table_sum', () => {
  const rows = [{ amount: '100.50' }, { amount: '200.25' }];
  const rule: ValidationRule = {
    id: 'line_items_sum',
    type: 'table_sum',
    table_key: 'line_items',
    column_key: 'amount',
    target_key: 'subtotal',
  };

  it('sums a multi-row table', () => {
    const fields = [field('line_items', rows), field('subtotal', '300.75')];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(true);
    expect(result.message_en).toContain('2 rows');
  });

  it('flags a row-sum mismatch with a signed delta', () => {
    const fields = [field('line_items', rows), field('subtotal', '301.25')];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(false);
    expect(result.delta).toBe('-0.50');
    expect(result.issue_code).toBe('sum_mismatch');
  });

  it('fails and pinpoints row when a line item amount is missing', () => {
    const fields = [
      field('line_items', [{ amount: '100.00' }, { amount: '' }]),
      field('subtotal', '100.00'),
    ];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(false);
    expect(result.issue_code).toBe('missing_value');
    expect(result.message_zh).toContain('第 2 行');
    expect(result.row_issues).toEqual([
      { row_index: 2, column_key: 'amount', reason: 'missing', raw_value: '' },
    ]);
  });

  it('fails and pinpoints row when a line item amount is invalid text', () => {
    const fields = [
      field('line_items', [{ amount: '100.00' }, { amount: '待确认' }]),
      field('subtotal', '100.00'),
    ];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(false);
    expect(result.issue_code).toBe('invalid_format');
    expect(result.message_zh).toContain('第 2 行');
    expect(result.row_issues).toEqual([
      { row_index: 2, column_key: 'amount', reason: 'invalid', raw_value: '待确认' },
    ]);
  });
});

describe('date_order', () => {
  const rule: ValidationRule = {
    id: 'date_order',
    type: 'date_order',
    start_key: 'start_date',
    end_key: 'end_date',
  };

  it('accepts an end date after the start date', () => {
    const fields = [field('start_date', '2026-01-01'), field('end_date', '2026-02-01')];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(true);
    expect(result.message_en).toContain('31 days');
  });

  it('rejects an inverted date range', () => {
    const fields = [field('start_date', '2026-03-01'), field('end_date', '2026-01-30')];

    const [result] = evaluateValidationRules([rule], fields);

    expect(result.passed).toBe(false);
    expect(result.delta).toBe('-30d');
  });
});

describe('regex', () => {
  const rule: ValidationRule = {
    id: 'invoice_no_format',
    type: 'regex',
    field_key: 'invoice_no',
    pattern: '^INV-\\d{4}-\\d{3}$',
  };

  it('accepts a matching invoice number', () => {
    const [result] = evaluateValidationRules([rule], [field('invoice_no', 'INV-2026-001')]);

    expect(result.passed).toBe(true);
  });

  it('rejects a non-matching invoice number', () => {
    const [result] = evaluateValidationRules([rule], [field('invoice_no', '2026/001')]);

    expect(result.passed).toBe(false);
  });

  it('treats an invalid pattern as non-blocking', () => {
    const broken: ValidationRule = { ...rule, pattern: '([unclosed' };

    const [result] = evaluateValidationRules([broken], [field('invoice_no', 'whatever')]);

    expect(result.passed).toBe(true);
  });
});

describe('edge cases', () => {
  it('returns nothing without rules or fields', () => {
    expect(evaluateValidationRules(undefined, invoiceFields)).toEqual([]);
    expect(evaluateValidationRules([], invoiceFields)).toEqual([]);
    expect(evaluateValidationRules([mathRule], [])).toEqual([]);
  });

  it('skips a rule without a known type', () => {
    const unknown = { id: 'x', type: undefined } as unknown as ValidationRule;

    expect(evaluateValidationRules([unknown], invoiceFields)).toEqual([]);
  });

  it('falls back to the rule id when no names are provided', () => {
    const [result] = evaluateValidationRules(
      [{ ...mathRule, name_zh: undefined, name_en: undefined }],
      invoiceFields
    );

    expect(result.name_en).toBe('invoice_math_total');
  });
});

it('blocks invalid B/L quantities and conflicting package units before approval', () => {
  const rules: ValidationRule[] = ['bl_number', 'package_count', 'gross_weight_kg', 'volume_cbm'].map(key =>
    ({ id: key, type: 'bol', field_key: key, aliases: { CTNS: 'CTNS', PLT: 'PLTS' } }));
  const results = evaluateValidationRules(rules, [
    field('bl_number', '  '), field('package_count', '4 CTNS'), field('package_unit', 'PLT'),
    field('gross_weight_kg', '10 lb'), field('volume_cbm', '12 CU.M'),
  ]);
  expect(results.map(r => r.passed)).toEqual([false, false, false, true]);
});

it('requires distinct container numbers matching the declared count', () => {
  const rules: ValidationRule[] = [{ id: 'idCount', type: 'bol', field_key: 'container_numbers' }];
  const check = (ids: string) => evaluateValidationRules(rules, [
    field('container_count', '2'), field('container_numbers', ids),
  ])[0].passed;
  expect(check('ABCU1234567')).toBe(false);
  expect(check('ABCU1234567, abcu 1234567')).toBe(false);
  expect(check('ABCU1234567, XYZU 7654321')).toBe(true);
});

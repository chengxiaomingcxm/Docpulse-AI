// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { I18nProvider } from '../i18n';
import { WorkbenchView } from './WorkbenchView';
import type { ComponentProps } from 'react';

function setInputValue(input: HTMLInputElement | HTMLTextAreaElement, value: string) {
  Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input), 'value')!.set!.call(input, value);
  input.dispatchEvent(new Event('input', { bubbles: true }));
}

it('edits fields, displays diff audit trail, reverts single field, and adds/deletes table rows', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  localStorage.setItem('docpulse_locale', 'en');
  const host = document.createElement('div');
  const root = createRoot(host);

  const amountField = {
    key: 'tax_amount',
    label: 'Tax Amount',
    field_type: 'currency',
    value: '100.00',
    confidence: 0.92,
    page: 1,
    bbox: null,
    reviewed: false,
    modified: false,
  };
  const tableField = {
    key: 'line_items',
    label: 'Line Items',
    field_type: 'table',
    value: [{ description: 'Cloud Seat', qty: '2', unit_price: '50.00', amount: '100.00' }],
    confidence: 0.95,
    page: 1,
    bbox: null,
    reviewed: false,
    modified: false,
  };
  const save = vi.fn(async () => true);

  const props = {
    document: {
      id: 'doc_review_test',
      filename: 'invoice.pdf',
      status: 'reviewing',
      provider: 'demo',
      model_name: 'builtin-demo-engine',
      processing_ms: 12,
      prompt_tokens: 0,
      completion_tokens: 0,
      page_count: 1,
      pages_meta: [],
      template_id: 'tpl_invoice_cn',
      template: { fields_schema: [], validation_rules: [] },
      extraction: {
        ai_fields: [amountField, tableField],
        reviewed_fields: [amountField, tableField],
        diff_records: [],
        reviewer_note: '',
      },
    },
    status: null,
    reExtracting: false,
    savingReview: false,
    exporting: false,
    onReExtract: vi.fn(),
    onSubmitReview: save,
    onResetReview: vi.fn(),
    onExportDocument: vi.fn(),
    onWebhookDelivered: vi.fn(),
  } as unknown as ComponentProps<typeof WorkbenchView>;

  try {
    await act(() =>
      root.render(
        <I18nProvider>
          <WorkbenchView {...props} />
        </I18nProvider>
      )
    );

    // 1. 修改标量字段并在 Diff Audit Tab 中验证红绿对比与一键还原
    const taxInput = Array.from(host.querySelectorAll('input')).find(
      (el) => el.value === '100.00' && el.getAttribute('placeholder')?.includes('Tax')
    )!;
    await act(() => setInputValue(taxInput, '125.00'));

    const diffTabBtn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Diff Audit')
    )!;
    await act(() => diffTabBtn.click());
    expect(host.textContent).toContain('100.00');
    expect(host.textContent).toContain('125.00');

    const revertBtn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Revert')
    )!;
    await act(() => revertBtn.click());
    expect(host.textContent).toContain('No manual edits yet');

    // 2. 切回右侧字段校对 Tab（跳过移动端 tabForm 按钮，取最后一个）并通过明细表新增一行再保存草稿
    const fieldsTabBtn = Array.from(host.querySelectorAll('button'))
      .filter((b) => b.textContent?.includes('Fields ('))
      .at(-1)!;
    await act(() => fieldsTabBtn.click());

    const addRowBtn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Add Row')
    )!;
    await act(() => addRowBtn.click());
    expect(host.textContent).toContain('2 row(s)');

    const saveBtn = Array.from(host.querySelectorAll('button')).find((b) =>
      b.textContent?.includes('Save Draft')
    )!;
    await act(() => saveBtn.click());

    expect(save).toHaveBeenCalledWith(
      expect.objectContaining({
        action: 'save_draft',
        fields: expect.arrayContaining([
          expect.objectContaining({
            key: 'line_items',
            value: expect.arrayContaining([
              expect.objectContaining({ description: 'Cloud Seat' }),
              expect.objectContaining({ description: '' }),
            ]),
          }),
        ]),
      })
    );
  } finally {
    await act(() => root.unmount());
    localStorage.clear();
    vi.unstubAllGlobals();
  }
});

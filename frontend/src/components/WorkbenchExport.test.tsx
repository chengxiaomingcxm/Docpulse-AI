// @vitest-environment jsdom
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { I18nProvider } from '../i18n';
import { WorkbenchView } from './WorkbenchView';
import type { ComponentProps } from 'react';

it.each([true, false])('saves edited tax before exporting, save success = %s', async success => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  localStorage.setItem('docpulse_locale', 'en');
  const host = document.createElement('div');
  const root = createRoot(host);
  const field = {key:'tax_amount', label:'Tax Amount', value:'123.45', confidence:0.95};
  const save = vi.fn(async () => success);
  const download = vi.fn();
  const props = {
    document: {id:'test', filename:'invoice.pdf', status:'reviewing', pages_meta:[],
      template_id:'tpl_invoice_cn', template:{fields:[],validation_rules:[]},
      extraction:{ai_fields:[field], reviewed_fields:[field], diff_records:[]}},
    onSubmitReview:save, onExportDocument:download,
  } as unknown as ComponentProps<typeof WorkbenchView>;
  try {
    await act(() => root.render(<I18nProvider><WorkbenchView {...props}/></I18nProvider>));
    const input = Array.from(host.querySelectorAll('input,textarea')).find(e =>
      (e as HTMLInputElement).value === '123.45')!;
    await act(() => {
      Object.getOwnPropertyDescriptor(Object.getPrototypeOf(input),'value')!.set!.call(input,'768.00');
      input.dispatchEvent(new Event('input',{bubbles:true}));
    });
    for (const label of ['Draft Export','Export Excel Draft']) {
      await act(() => Array.from(host.querySelectorAll('button')).find(b => b.textContent?.includes(label))!.click());
    }
    expect(save).toHaveBeenCalledWith(expect.objectContaining({
      action:'save_draft', fields:[expect.objectContaining({key:'tax_amount',value:'768.00'})],
    }));
    expect(download).toHaveBeenCalledTimes(success ? 1 : 0);
  } finally {
    await act(() => root.unmount());
    localStorage.clear();
    vi.unstubAllGlobals();
  }
});

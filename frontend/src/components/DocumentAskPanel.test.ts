// @vitest-environment jsdom
import { act, createElement } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { DocumentAskPanel } from './DocumentAskPanel';
import { api } from '../lib/api';
import type { DocumentDetail, DocumentAskResponse } from '../types';

vi.mock('../i18n', () => ({ useI18n: () => ({ locale: 'en', t: (key: string) => key }) }));
vi.mock('../lib/api', () => ({ api: { askDocument: vi.fn() } }));

it('ignores a late answer and citation after switching documents', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  HTMLElement.prototype.scrollIntoView = vi.fn();
  const host = document.createElement('div');
  const root = createRoot(host);
  const focus = vi.fn();
  const show = (id: string) => act(() => root.render(createElement(DocumentAskPanel, {
    document: { id } as DocumentDetail, provider: 'demo', activeCitation: null,
    onFocusCitation: focus, onAppendReviewerNote: vi.fn(),
  })));
  let resolve!: (value: DocumentAskResponse) => void;
  const late = new Promise<DocumentAskResponse>((done) => { resolve = done; });
  const ask = vi.mocked(api.askDocument);
  ask.mockReturnValueOnce(late);
  try {
    await show('A');
    await act(() => host.querySelector('button')!.click());
    await show('B');
    expect(ask.mock.calls[0][2]?.aborted).toBe(true);
    await act(async () => {
      resolve({ answer: 'old answer', citations: [{ bbox: null }] } as DocumentAskResponse);
      await late;
    });
    expect(host.textContent).not.toContain('old answer');
    expect(focus).not.toHaveBeenCalled();
    ask.mockReturnValueOnce(new Promise(() => {}));
    await act(() => host.querySelector('button')!.click());
    expect(ask).toHaveBeenLastCalledWith('B', expect.objectContaining({ history: [] }), expect.anything());
  } finally {
    act(() => root.unmount());
    vi.unstubAllGlobals();
  }
});

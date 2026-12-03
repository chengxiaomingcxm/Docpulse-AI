import type { RuntimeByokConfig } from '../types';

const STORAGE_KEY = 'docpulse_runtime_byok_v1';

export function loadByokConfig(): RuntimeByokConfig | null {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<RuntimeByokConfig>;
    if (!parsed || !parsed.provider) return null;
    const cfg: RuntimeByokConfig = {
      provider: parsed.provider,
      apiKey: (parsed.apiKey ?? '').trim(),
      baseUrl: (parsed.baseUrl ?? '').trim(),
      model: (parsed.model ?? '').trim(),
    };
    if (cfg.provider === 'custom') {
      if (!cfg.baseUrl && !cfg.apiKey) return null;
    } else if (!cfg.apiKey) {
      return null;
    }
    return cfg;
  } catch {
    return null;
  }
}

export function saveByokConfig(cfg: RuntimeByokConfig | null): void {
  try {
    if (!cfg) {
      window.sessionStorage.removeItem(STORAGE_KEY);
      return;
    }
    window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(cfg));
  } catch {
    // 忽略无痕模式或存储受限错误
  }
}

export function getByokHeaders(): Record<string, string> {
  const cfg = loadByokConfig();
  if (!cfg) return {};
  const headers: Record<string, string> = {
    'X-BYOK-Provider': cfg.provider,
  };
  if (cfg.apiKey) headers['X-BYOK-Api-Key'] = cfg.apiKey;
  if (cfg.baseUrl) headers['X-BYOK-Base-Url'] = cfg.baseUrl;
  if (cfg.model) headers['X-BYOK-Model'] = cfg.model;
  return headers;
}

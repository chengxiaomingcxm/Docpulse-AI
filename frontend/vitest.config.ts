import { defineConfig } from 'vitest/config';

export default defineConfig({
  test: {
    // 纯逻辑单测（校验引擎等），不需要 DOM 环境。
    environment: 'node',
    include: ['src/**/*.test.{ts,tsx}'],
  },
});

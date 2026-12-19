import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';

const srcDir = path.resolve(__dirname, '../..');

describe('Vite dev optimizeDeps', () => {
  it('pre-bundles the lazily loaded pdf.js worker so opening the e-sign PDF viewer does not force a reload', () => {
    const config = fs.readFileSync(path.resolve(srcDir, '../vite.config.js'), 'utf8');
    const optimizeBlock = config.match(/optimizeDeps:\s*\{[\s\S]*?\}/);
    expect(optimizeBlock).not.toBeNull();
    expect(optimizeBlock[0]).toMatch(/include:\s*\[[^\]]*['"]pdfjs-dist\/build\/pdf\.worker\.mjs['"]/);

    const polyfill = fs.readFileSync(path.resolve(srcDir, 'pdf-worker-polyfill.js'), 'utf8');
    expect(polyfill).toContain('pdfjs-dist/build/pdf.worker.mjs');

    const hook = fs.readFileSync(path.resolve(srcDir, 'hooks/useEsignPdfDocument.js'), 'utf8');
    expect(hook).toContain('pdf-worker-polyfill.js?worker&url');
  });
});

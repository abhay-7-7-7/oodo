import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { buildSync } from 'esbuild';

function loadTsExport(filePath, exportName) {
  const res = buildSync({
    entryPoints: [filePath],
    bundle: false,
    write: false,
    format: 'cjs',
    platform: 'node',
    target: 'node20',
  });
  const code = res.outputFiles[0].text;
  const mod = { exports: {} };
  const fn = new vm.Script(`(function(exports, module) { ${code} })`).runInThisContext();
  fn(mod.exports, mod);
  return mod.exports[exportName];
}

function flatten(obj, prefix = '', out = {}) {
  for (const [k, v] of Object.entries(obj)) {
    const key = prefix ? `${prefix}.${k}` : k;
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      flatten(v, key, out);
    } else {
      out[key] = String(v ?? '');
    }
  }
  return out;
}

const ALLOW_SAME = new Set([
  'FairQueue',
  'AgriPulse',
  'GeoRoute',
  'FieldProof',
  'Weather data by Open-Meteo.com (CC BY 4.0)',
  'EN',
  'UPI',
  'GPS',
  'OTP',
  'CSV',
  'API',
  'GST',
  '0%',
]);

const en = flatten(loadTsExport(path.resolve('src/lib/i18n/en.ts'), 'en'));
const hi = flatten(loadTsExport(path.resolve('src/lib/i18n/hi.ts'), 'hi'));

const errors = [];

for (const [key, enVal] of Object.entries(en)) {
  if (!(key in hi)) {
    errors.push(`Missing Hindi key: ${key}`);
    continue;
  }
  const hiVal = hi[key].trim();
  if (!hiVal) {
    errors.push(`Empty Hindi translation for: ${key}`);
    continue;
  }
  if (hiVal === enVal.trim() && !ALLOW_SAME.has(hiVal)) {
    // Allow short punctuation/placeholder-only strings
    const stripped = hiVal.replace(/\{\{[^}]+\}\}/g, '').trim();
    if (/[a-zA-Z]{3,}/.test(stripped)) {
      errors.push(`Untranslated Hindi value (matches English) for ${key}: "${hiVal}"`);
    }
  }
}

for (const key of Object.keys(hi)) {
  if (!(key in en)) {
    errors.push(`Extra Hindi key missing from en.ts: ${key}`);
  }
}

if (errors.length > 0) {
  console.error(`i18n:check failed with ${errors.length} issue(s):\n- ${errors.join('\n- ')}`);
  process.exit(1);
}

console.log(`i18n:check passed (${Object.keys(en).length} keys verified in EN and HI).`);

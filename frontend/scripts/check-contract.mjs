import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, '..');
const backendOpenApiPath = path.resolve(frontendRoot, '..', 'openapi.json');
const frontendOpenApiPath = path.resolve(frontendRoot, 'contracts', 'openapi.json');

if (!fs.existsSync(backendOpenApiPath)) {
  console.error(`Backend OpenAPI file not found: ${backendOpenApiPath}`);
  process.exit(1);
}
if (!fs.existsSync(frontendOpenApiPath)) {
  console.error(`Frontend contract OpenAPI file not found: ${frontendOpenApiPath}`);
  process.exit(1);
}

const normalize = (raw) => JSON.stringify(JSON.parse(raw), null, 2);
const backendJson = normalize(fs.readFileSync(backendOpenApiPath, 'utf8'));
const frontendJson = normalize(fs.readFileSync(frontendOpenApiPath, 'utf8'));

if (backendJson !== frontendJson) {
  console.error('CONTRACT DRIFT DETECTED: frontend/contracts/openapi.json differs from ../openapi.json.');
  console.error('Run: python -m scripts.export_openapi && copy openapi.json frontend/contracts/openapi.json && npm --prefix frontend run gen:api');
  process.exit(1);
}

const parsed = JSON.parse(backendJson);
console.log(`Contract check OK (${Object.keys(parsed.paths || {}).length} paths matched).`);

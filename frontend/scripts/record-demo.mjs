import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const docsDir = path.resolve('..', 'docs');
const screensDir = path.join(docsDir, 'screens');
fs.mkdirSync(screensDir, { recursive: true });

execSync('npx playwright test --config=playwright.record.config.ts', {
  stdio: 'inherit',
  env: { ...process.env, RECORD_SCREENS: 'true' },
});

const resultsRoot = path.resolve('test-results-record');
if (fs.existsSync(resultsRoot)) {
  const dirs = fs.readdirSync(resultsRoot, { withFileTypes: true });
  for (const d of dirs) {
    if (!d.isDirectory()) continue;
    const videoSrc = path.join(resultsRoot, d.name, 'video.webm');
    if (fs.existsSync(videoSrc)) {
      fs.copyFileSync(videoSrc, path.join(docsDir, 'demo-backup.webm'));
      console.log('Saved backup video to docs/demo-backup.webm');
    }
    const files = fs.readdirSync(path.join(resultsRoot, d.name));
    for (const f of files) {
      if (f.endsWith('.png')) {
        fs.copyFileSync(
          path.join(resultsRoot, d.name, f),
          path.join(screensDir, `golden-${f}`),
        );
      }
    }
  }
}

'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const ROOT = path.join(__dirname, '..');

test('IndexNow key file exists, is 32-64 hex chars and holds exactly its own name', () => {
  const files = fs.readdirSync(ROOT).filter((f) => /^[0-9a-f]{32,64}\.txt$/.test(f));
  assert.strictEqual(files.length, 1);
  assert.strictEqual(fs.readFileSync(path.join(ROOT, files[0]), 'utf8'), files[0].slice(0, -4));
});

test('submit --dry-run lists the sitemap URLs and the key location', () => {
  const out = execFileSync(process.execPath, ['scripts/indexnow-submit.mjs', '--local', '--dry-run'], { cwd: ROOT, encoding: 'utf8' });
  const payload = JSON.parse(out.slice(0, out.lastIndexOf('}') + 1));
  const locs = [...fs.readFileSync(path.join(ROOT, 'sitemap.xml'), 'utf8').matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  assert.deepStrictEqual(payload.urlList, [...new Set(locs)]);
  assert.strictEqual(payload.host, 'www.huntz.ai');
  assert.strictEqual(payload.keyLocation, `https://www.huntz.ai/${payload.key}.txt`);
});

test('submit --urls --dry-run submits only the given subset', () => {
  const out = execFileSync(process.execPath, ['scripts/indexnow-submit.mjs', '--urls', 'https://www.huntz.ai/about,https://www.huntz.ai/faq', '--dry-run'], { cwd: ROOT, encoding: 'utf8' });
  const payload = JSON.parse(out.slice(0, out.lastIndexOf('}') + 1));
  assert.deepStrictEqual(payload.urlList, ['https://www.huntz.ai/about', 'https://www.huntz.ai/faq']);
});

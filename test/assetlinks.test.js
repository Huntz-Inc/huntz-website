'use strict';
// Tests for the Android Digital Asset Links file served at
// /.well-known/assetlinks.json. Google fetches it on each host and follows no
// redirects, so the file must exist, be JSON-typed, and not be bounced by the
// apex redirect rule.
//
//     npm test          (or: node --test "test/*.test.js")

const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const FILE = '.well-known/assetlinks.json';
const URL_PATH = '/.well-known/assetlinks.json';
const vercel = JSON.parse(fs.readFileSync(path.join(ROOT, 'vercel.json'), 'utf8'));
const links = JSON.parse(fs.readFileSync(path.join(ROOT, FILE), 'utf8'));

test('assetlinks.json is a single android_app statement for ai.huntz.app', () => {
  assert.ok(Array.isArray(links));
  assert.equal(links.length, 1);
  const [stmt] = links;
  assert.deepEqual(stmt.relation, ['delegate_permission/common.handle_all_urls']);
  assert.equal(stmt.target.namespace, 'android_app');
  assert.equal(stmt.target.package_name, 'ai.huntz.app');
});

test('fingerprints are well-formed, unique, and include the Play app signing key', () => {
  const prints = links[0].target.sha256_cert_fingerprints;
  assert.ok(Array.isArray(prints) && prints.length > 0);
  for (const f of prints) {
    assert.match(f, /^([0-9A-F]{2}:){31}[0-9A-F]{2}$/, f);
  }
  assert.equal(new Set(prints).size, prints.length, 'duplicate fingerprint');
  assert.ok(prints.some((f) => f.startsWith('9D:69:7D:F5')), 'Play app signing fingerprint missing');
});

test('vercel.json pins Content-Type application/json for assetlinks.json', () => {
  const rule = (vercel.headers || []).find((h) => h.source === URL_PATH);
  assert.ok(rule, 'no headers rule for ' + URL_PATH);
  const ct = rule.headers.find((h) => h.key.toLowerCase() === 'content-type');
  assert.equal(ct && ct.value, 'application/json');
});

test('the apex redirect does not match assetlinks.json', () => {
  for (const rule of vercel.redirects || []) {
    const rx = new RegExp(`^${rule.source}$`);
    assert.equal(rx.test(URL_PATH), false, `redirect ${rule.source} would move ${URL_PATH}`);
  }
});

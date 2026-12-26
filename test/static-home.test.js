'use strict';
// The home page is served as final HTML (build/prerender.py renders the Claude
// Design template at build time): a crawler that does not run JavaScript must
// not see template markers, and the page no longer ships the React/dc-runtime
// bundle. These tests cover the committed index.html, the Vercel function's
// fallback copy, the Hunt card template, the output of api/home.js, and
// build/home.js (the small vanilla script that replaced the runtime).
//
//     npm test

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const home = require('../api/home');

const ROOT = path.join(__dirname, '..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const MARKERS = [/\{\{/, /<sc-if/, /<sc-for/, /<x-dc/, /\sstyle-(hover|focus|active)=/, /hint-placeholder/];

const now = new Date('2026-10-01T00:00:00Z');
const item = (id, extra = {}) => ({
  id, title: 'Read with Jordan', description: 'Read and reflect daily.', creatorDisplayName: 'Jordan',
  startAt: '2026-10-20T07:00:00Z', timeZone: 'America/Los_Angeles', enrollmentStatus: 'OPEN', visibility: 'PUBLIC',
  duration: { windowCount: 21, windowUnitLabel: 'day' }, summaryLabel: 'Reflection each day',
  stakeRange: { minMinor: '2500', maxMinor: '50000' }, ...extra,
});
const page = (items) => ({ status: 200, json: async () => ({ items, nextCursor: null }) });

async function render(fetchImpl) {
  const result = { headers: {} };
  await home.handle({ url: '/' }, { setHeader: (k, v) => { result.headers[k] = v; }, end: (b) => { result.body = b; } },
    { fetchImpl, now });
  return result;
}

test('index.html, the function fallback and the Hunt card template carry no template markers', () => {
  for (const rel of ['index.html', 'api/_lib/home-fallback.html', 'api/_lib/hunt-card.html']) {
    const t = read(rel);
    for (const re of MARKERS) assert.doesNotMatch(t, re, `${rel} matches ${re}`);
    assert.doesNotMatch(t, /\/assets\/app\.[0-9a-f]{8}\.js/, `${rel} loads the design runtime bundle`);
  }
  assert.equal(read('api/_lib/home-fallback.html'), read('index.html'));
  assert.equal(fs.readdirSync(path.join(ROOT, 'assets')).filter((f) => /^app\./.test(f)).length, 0, 'no runtime bundle in assets/');
});

test('the Hunt card hover rule the template used to apply at runtime is a stylesheet rule the page carries', () => {
  const card = read('api/_lib/hunt-card.html');
  const cls = card.match(/<div class="(hzp-[0-9a-f]{8})" data-plate=""/);
  assert.ok(cls, 'card carries a generated hover class');
  const page = read('index.html');
  assert.ok(page.includes(`.${cls[1]}:hover{`), 'the page defines that hover rule');
  assert.match(page.match(new RegExp(`\\.${cls[1]}:hover\\{[^}]*\\}`))[0], /background:#C24E1F !important/);
});

test('the home page ships no form: no email field, no waitlist endpoint, no hidden states, and both store buttons in the closing section', () => {
  const t = read('index.html');
  assert.doesNotMatch(t, /<form|<input|data-hz-form|data-hz="(?:idle|err|sub)"|NOTIFY ME|ANDROID LAUNCHES/);
  assert.doesNotMatch(t, /\[data-hz\]\[hidden\]/, 'the hidden-state rule went with the form states');
  assert.doesNotMatch(t, /JOIN THE WAITLIST/);
  // Apple's badge is the hero's; the closing section carries the two store buttons instead.
  assert.equal((t.match(/data-appstore-badge/g) || []).length >= 1, true);
  assert.match(t, /<span>App Store<\/span><\/a>\s*<a [^>]*href="https:\/\/play\.google\.com\/store\/apps\/details\?id=ai\.huntz\.app"[^>]*>[\s\S]*?<span>Google Play<\/span><\/a>/);
});

test('head: one viewport meta, the meta description equals og:description, Smart App Banner and analytics kept', () => {
  const t = read('index.html');
  assert.equal((t.match(/name="viewport"/g) || []).length, 1);
  assert.equal(t.match(/<meta name="description" content="([^"]*)">/)[1], t.match(/<meta property="og:description" content="([^"]*)">/)[1]);
  assert.match(t, /<meta name="apple-itunes-app" content="app-id=6802558635">/);
  assert.match(t, /<meta property="og:image" /);
  assert.match(t, /posthog|data-hz-analytics|website_/i);
});

test('structured data parses: Organization with sameAs and description, WebSite, MobileApplication', () => {
  const blocks = [...read('index.html').matchAll(/<script type="application\/ld\+json">(.*?)<\/script>/gs)].map((m) => JSON.parse(m[1]));
  const by = (type) => blocks.find((b) => b['@type'] === type);
  const org = by('Organization');
  assert.deepEqual(org.sameAs, ['https://apps.apple.com/app/id6802558635', 'https://play.google.com/store/apps/details?id=ai.huntz.app']);
  assert.ok(org.description && !/[–—]/.test(org.description));
  assert.ok(by('WebSite'));
  const app = by('MobileApplication');
  assert.equal(app.name, 'Huntz');
  assert.equal(app.operatingSystem, 'iOS, Android');
  assert.equal(app.applicationCategory, 'LifestyleApplication');
  assert.equal(app.url, 'https://apps.apple.com/app/id6802558635');
  assert.deepEqual(app.offers, { '@type': 'Offer', price: '0', priceCurrency: 'USD' });
  for (const b of blocks) assert.ok(!('aggregateRating' in b) && b['@type'] !== 'FAQPage' && b['@type'] !== 'HowTo');
});

test('api/home.js output with two live Hunts has no markers and shows both cards', async () => {
  const r = await render(async () => page([item('hunt-a'), item('hunt-b', { title: 'Ship {{ every }} day <sc-if>' })]));
  for (const re of MARKERS) assert.doesNotMatch(r.body, re, `matches ${re}`);
  const rail = r.body.split('<!-- HUNT_RAIL_START -->')[1].split('<!-- HUNT_RAIL_END -->')[0];
  assert.equal((rail.match(/data-hunt-link=""/g) || []).length, 2);
  assert.match(rail, /href="https:\/\/huntz\.ai\/hunt\/hunt-a"/, 'Hunt links stay on the apex (Universal Links)');
  assert.ok(!rail.includes('<sc-if'), 'host text cannot inject markup');
  assert.equal(r.headers['Cache-Control'].includes('s-maxage'), true);
});

test('api/home.js output when Discover is unavailable (null) serves the static fallback, also marker-free', async () => {
  const r = await render(async () => ({ status: 503, json: async () => ({}) }));
  assert.equal(r.headers['Cache-Control'], 'no-store');
  for (const re of MARKERS) assert.doesNotMatch(r.body, re, `matches ${re}`);
  assert.equal(r.body, read('api/_lib/home-fallback.html'));
});

test('api/home.js with no open Hunts says so, marker-free', async () => {
  const r = await render(async () => page([]));
  for (const re of MARKERS) assert.doesNotMatch(r.body, re);
  assert.match(r.body, /No Hunts are open right now/);
});

// ------------------------------------------------------------------ build/home.js

/** Runs build/home.js against a stub DOM and returns the handlers it wired and the requests it made. */
function boot() {
  const handlers = {};
  const root = {
    addEventListener: (t, fn) => { handlers[t] = fn; },
    querySelector: () => null,
    querySelectorAll: () => [],
  };
  const requests = [];
  const context = {
    document: { getElementById: (id) => (id === 'top' ? root : null), fonts: null },
    fetch: (url, opts) => { requests.push({ url, opts }); return Promise.resolve({}); },
    matchMedia: () => ({ matches: true }), requestAnimationFrame: () => 0, cancelAnimationFrame() {}, setTimeout: () => 0,
    clearTimeout() {}, scrollY: 0, innerWidth: 1000, innerHeight: 800, addEventListener() {}, removeEventListener() {},
    IntersectionObserver: function () { this.observe = () => {}; this.disconnect = () => {}; },
    performance: { now: () => 0 }, encodeURIComponent, String, Math, Array, RegExp, Promise, Object,
  };
  vm.runInNewContext(read('build/home.js'), context);
  return { handlers, requests };
}

test('build/home.js wires the FAQ and the rail only: no submit handler, no request, no waitlist endpoint', () => {
  const h = boot();
  assert.equal(typeof h.handlers.click, 'function');
  assert.equal(typeof h.handlers.keydown, 'function');
  assert.equal(h.handlers.submit, undefined, 'there is no form to submit');
  assert.equal(h.requests.length, 0);
  assert.doesNotMatch(read('build/home.js'), /WAITLIST|userGroup|fetch\(|loops\.so/);
});

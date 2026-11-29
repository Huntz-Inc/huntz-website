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

test('the Android notify form ships its three states as static elements, idle visible, error and success hidden', () => {
  const t = read('index.html');
  assert.equal((t.match(/<form[^>]*data-hz-form/g) || []).length, 1);
  assert.match(t, /<div id="waitlist"[\s\S]*?<form[^>]*data-hz-form[\s\S]*?>NOTIFY ME<\/button>/);
  assert.match(t, /data-hz="idle"(?! hidden)/);
  assert.match(t, /data-hz="err" hidden/);
  assert.match(t, /data-hz="sub" hidden/);
  assert.match(t, /\[data-hz\]\[hidden\]\{display:none !important\}/, 'hidden wins over the elements\' inline display');
  assert.match(t, /YOU'RE IN\. WE'LL EMAIL YOU WHEN ANDROID LAUNCHES\./);
  // The App Store branch only: nothing of the waitlist branch is left to read as text.
  assert.doesNotMatch(t, /JOIN THE WAITLIST/);
  assert.equal((t.match(/data-appstore-badge/g) || []).length >= 2, true);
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
  assert.deepEqual(org.sameAs, ['https://apps.apple.com/app/id6802558635']);
  assert.ok(org.description && !/[–—]/.test(org.description));
  assert.ok(by('WebSite'));
  const app = by('MobileApplication');
  assert.equal(app.name, 'Huntz');
  assert.equal(app.operatingSystem, 'iOS');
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

/** Runs build/home.js against a stub DOM and returns the handlers and elements it wired. */
function boot() {
  const els = {};
  const mk = (name, extra = {}) => (els[name] = { hidden: false, disabled: false, textContent: '', value: '', style: {}, ...extra });
  const input = mk('input', { value: '' });
  const trap = mk('trap', { value: '' });
  const btn = mk('btn', { textContent: 'NOTIFY ME' });
  const form = mk('form', { querySelector: (s) => (s === 'input[type="email"]' ? input : s === 'button[type="submit"]' ? btn
    : s.startsWith('input[name=') ? trap : null) });
  mk('err', { hidden: true }); mk('idle'); mk('sub', { hidden: true });
  const handlers = {};
  const root = {
    addEventListener: (t, fn) => { handlers[t] = fn; },
    querySelector: (s) => (s === 'form[data-hz-form]' ? form : s === '[data-hz="err"]' ? els.err : s === '[data-hz="idle"]' ? els.idle
      : s === '[data-hz="sub"]' ? els.sub : null),
    querySelectorAll: () => [],
  };
  const requests = [];
  let reply = async () => ({ status: 200, ok: true, json: async () => ({ success: true }) });
  const context = {
    document: { getElementById: (id) => (id === 'top' ? root : null), fonts: null },
    fetch: (url, opts) => { requests.push({ url, opts }); return reply(); },
    matchMedia: () => ({ matches: true }), requestAnimationFrame: () => 0, cancelAnimationFrame() {}, setTimeout: () => 0,
    clearTimeout() {}, scrollY: 0, innerWidth: 1000, innerHeight: 800, addEventListener() {}, removeEventListener() {},
    IntersectionObserver: function () { this.observe = () => {}; this.disconnect = () => {}; },
    performance: { now: () => 0 }, encodeURIComponent, String, Math, Array, RegExp, Promise, Object,
  };
  vm.runInNewContext(read('build/home.js'), context);
  const submit = async (email, replyFn) => {
    input.value = email; if (replyFn) reply = replyFn;
    let prevented = 0;
    handlers.submit({ target: { matches: (s) => s === 'form[data-hz-form]', querySelector: form.querySelector }, preventDefault: () => { prevented++; } });
    await new Promise((r) => setImmediate(r));
    await new Promise((r) => setImmediate(r));
    return prevented;
  };
  return { els, requests, submit, trap };
}

test('notify form: an invalid email shows the message and sends nothing', async () => {
  const h = boot();
  assert.equal(await h.submit('nope'), 1);
  assert.equal(h.els.err.hidden, false);
  assert.match(h.els.err.textContent, /doesn't look right/);
  assert.equal(h.requests.length, 0);
});

test('notify form: a valid email posts the same body to the same Loops endpoint, then shows the confirmation', async () => {
  const h = boot();
  await h.submit(' a@b.co ');
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].url, 'https://app.loops.so/api/newsletter-form/cmwilpplp044x0jylopv2w9nf');
  assert.equal(h.requests[0].opts.method, 'POST');
  assert.equal(h.requests[0].opts.headers['Content-Type'], 'application/x-www-form-urlencoded');
  assert.equal(h.requests[0].opts.body, 'email=a%40b.co&userGroup=android-notify&source=website');
  assert.equal(h.els.idle.hidden, true);
  assert.equal(h.els.sub.hidden, false);
  assert.equal(h.els.btn.disabled, false);
});

test('notify form: busy state while in flight, 429 and failure messages, "already on the list" counts as success', async () => {
  const h = boot();
  let release; const gate = new Promise((r) => { release = r; });
  const p = h.submit('a@b.co', async () => { await gate; return { status: 200, ok: true, json: async () => ({ success: true }) }; });
  await new Promise((r) => setImmediate(r));
  assert.equal(h.els.btn.disabled, true);
  assert.equal(h.els.btn.textContent, 'JOINING…');
  release(); await p;
  const rate = boot();
  await rate.submit('a@b.co', async () => ({ status: 429, ok: false, json: async () => ({}) }));
  assert.match(rate.els.err.textContent, /Too many tries\. Give it a minute/);
  assert.equal(rate.els.btn.textContent, 'NOTIFY ME');
  const bad = boot();
  await bad.submit('a@b.co', async () => ({ status: 500, ok: false, json: async () => ({}) }));
  assert.match(bad.els.err.textContent, /Couldn't join right now\. Try again, or email team@huntz\.ai\./);
  assert.equal(bad.els.idle.hidden, false);
  const dup = boot();
  await dup.submit('a@b.co', async () => ({ status: 400, ok: false, json: async () => ({ message: 'Email already on list' }) }));
  assert.equal(dup.els.sub.hidden, false);
  const net = boot();
  await net.submit('a@b.co', async () => { throw new Error('offline'); });
  assert.match(net.els.err.textContent, /Couldn't join right now/);
});

test('notify form: a filled honeypot gets a fake success and no request', async () => {
  const h = boot();
  h.trap.value = 'bot';
  await h.submit('a@b.co');
  assert.equal(h.requests.length, 0);
  assert.equal(h.els.sub.hidden, false);
});

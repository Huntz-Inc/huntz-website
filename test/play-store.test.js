'use strict';
// Tests for "Huntz is on Google Play" (2026-12-26): the home page's closing
// section carries one line of copy over two store buttons (build/assemble.py's
// (AS-3) and STORE_PILL), the Android notify form that used to sit there is
// gone, and a small script in NAV_JS points the "Download app" buttons at
// Google Play on an Android device (ANDROID_LINK_JS).
//
//     npm test          (or: node --test "test/*.test.js")
//
// index.html is generated (build/assemble.py) and never hand-edited, so these
// read the committed files, the same way build/check.py does.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');
const read = (rel) => fs.readFileSync(path.join(ROOT, rel), 'utf8');
const APP = 'https://apps.apple.com/app/id6802558635';
const PLAY = 'https://play.google.com/store/apps/details?id=ai.huntz.app';

const home = read('index.html');
const template = read('build/home-template.generated.html');
const CLOSING = home.slice(home.indexOf('<section id="cta"'), home.indexOf('<footer'));

/** The words a reader sees: tags gone, entities decoded, whitespace folded. */
function textOf(markup) {
  return markup
    .replace(/<svg[\s\S]*?<\/svg>/g, '')
    .replace(/<br\s*\/?>|<\/(?:div|p|h\d|li|section|article|nav|footer|a)>/g, ' ')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&')
    .replace(/\s+/g, ' ')
    .trim();
}

const FIN_FORM = CLOSING.slice(CLOSING.indexOf('<div id="fin-form"'), CLOSING.indexOf("WHAT'S LIVE"));
const PILLS = [...FIN_FORM.matchAll(/<a class="([^"]*)" href="([^"]*)" style="([^"]*)">([\s\S]*?)<\/a>/g)];

// ------------------------------------------------------- the closing section

test('closing: one short line, then the App Store button and the Google Play button, in that order', () => {
  assert.equal(PILLS.length, 2, 'exactly two buttons');
  assert.equal(textOf(FIN_FORM.slice(0, FIN_FORM.indexOf('<div data-store-buttons'))), 'Huntz is on iPhone and Android.');
  assert.equal(PILLS[0][2], APP);
  assert.equal(textOf(PILLS[0][4]), 'App Store');
  assert.equal(PILLS[1][2], PLAY);
  assert.equal(textOf(PILLS[1][4]), 'Google Play');
  assert.equal((CLOSING.match(new RegExp(PLAY.replace(/[?.]/g, '\\$&'), 'g')) || []).length, 1, 'the Play link appears once in the closing section');
});

test('closing: the buttons are the nav pill\'s own primitive (same classes, hover and active state, font, colour, radius)', () => {
  const nav = home.match(/<a class="([^"]*)" href="https:\/\/apps\.apple\.com\/app\/id6802558635" data-store-link="" style="([^"]*)">/);
  assert.ok(nav, 'the nav pill');
  for (const [, classes, , style] of PILLS) {
    assert.equal(classes, nav[1], 'the same generated hover and active classes as the nav pill');
    assert.match(style, /border-radius:999px;/);
    assert.match(style, /font:700 12px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:\.12em;/);
    assert.match(style, /color:#F3EFE7;background:#C24E1F;/);
    assert.doesNotMatch(style, /box-shadow|border:|linear-gradient/, 'no new treatment');
  }
  assert.equal(PILLS[0][3], PILLS[1][3], 'the two buttons share one style');
  assert.match(home, new RegExp(`\\.${nav[1].split(' ')[0]}:hover\\{background:#16130E !important;color:#F3EFE7 !important\\}`));
});

test('closing: the marks are inline, monochrome and the same size', () => {
  const marks = PILLS.map((p) => p[4].match(/<svg aria-hidden="true" viewBox="([^"]*)" width="(\d+)px" height="(\d+)px" style="flex:0 0 auto" xmlns="http:\/\/www\.w3\.org\/2000\/svg"><path fill="currentColor" d="[^"]+"\/><\/svg>/));
  assert.ok(marks[0] && marks[1], 'both buttons carry one inline currentColor path');
  assert.deepEqual(marks[0].slice(2), ['18', '18']);
  assert.deepEqual(marks[1].slice(2), ['18', '18']);
  assert.equal(marks[0][1], '0 0 384 512', 'the existing Apple mark');
  assert.doesNotMatch(FIN_FORM, /<img |<image /, 'no raster or external artwork in the closing buttons');
});

test('closing: side by side on desktop, stacked on a narrow column, with no footnote and no form', () => {
  assert.match(FIN_FORM, /<div data-store-buttons="" style="display:flex;flex-wrap:wrap;gap:12px">/);
  for (const p of PILLS) {
    assert.match(p[3], /flex:1 1 180px;max-width:220px;/, 'two 180px items wrap to a stack once the column cannot hold both');
  }
  assert.doesNotMatch(FIN_FORM, /<form|<input|<h3|NO SPAM|NOTIFY|Android Waitlist|id="waitlist"/);
  assert.equal(textOf(FIN_FORM), 'Huntz is on iPhone and Android. App Store Google Play', 'nothing else under or beside the buttons');
});

test('closing: the template and the static page agree, and the Component carries PLAY_STORE_URL beside APP_STORE_URL', () => {
  assert.match(template, /<a href="\{\{ playStoreUrl \}\}"/);
  assert.match(template, /APP_STORE_URL = 'https:\/\/apps\.apple\.com\/app\/id6802558635';\n  PLAY_STORE_URL = 'https:\/\/play\.google\.com\/store\/apps\/details\?id=ai\.huntz\.app';/);
  assert.match(template, /playStoreUrl: this\.PLAY_STORE_URL/);
  const py = read('build/assemble.py');
  assert.match(py, /^PLAY_STORE_URL = "https:\/\/play\.google\.com\/store\/apps\/details\?id=ai\.huntz\.app"$/m);
});

test('the Android notify form is gone: no email field, no honeypot, no endpoint, no handler, no link to it', () => {
  assert.doesNotMatch(home, /data-android-link|Android Waitlist|android-notify|NOTIFY ME|ANDROID LAUNCHES|Not on iPhone|Get notified for Android/);
  assert.doesNotMatch(home, /type="email"|aria-label="Email address"|list-manage|mailchimp|app\.loops\.so|b_b7144d02c740628b3280ff55f_3ee28a30af|id="waitlist"|focusWaitlist|data-hz-form|NOTIFY ME/i);
  assert.doesNotMatch(read('build/home.js'), /WAITLIST_ENDPOINT|WAITLIST_HONEYPOT|emailOk|setForm|userGroup/);
  assert.match(home, /<\/section>\n\n<footer data-screen-label="Footer"/);
});

test('the hero carries Apple\'s badge and Google\'s side by side, and has no "Not on iPhone" link', () => {
  const hero = home.slice(home.indexOf('<section id="hz-hero"'), home.indexOf('id="hz-phone"'));
  assert.equal((hero.match(/data-appstore-badge/g) || []).length, 1);
  assert.equal((hero.match(/data-playstore-badge/g) || []).length, 1);
  assert.doesNotMatch(hero, /Not on iPhone|Get notified|href="#waitlist"/);
});

test('"What\'s live" lists the Android app as on Google Play, not coming soon', () => {
  const card = home.slice(home.indexOf("WHAT'S LIVE"), home.indexOf('QUESTIONS?'));
  assert.deepEqual([...card.matchAll(/letter-spacing:-\.01em">([^<]*)<\/span><span[^>]*>([^<]*)<\/span>/g)].map((m) => [m[1], m[2]]), [
    ['iOS app', 'ON THE APP STORE'],
    ['Android app', 'ON GOOGLE PLAY'],
    ['Creator-hosted hunts', 'LIVE'],
    ['Private hunts with friends', 'LIVE'],
  ]);
});

// -------------------------------------------- the "Download app" buttons marked

test('every "Download app" button that points at the App Store carries data-store-link, on the home page and every shell page', () => {
  const pages = ['index.html', 'about.html', 'faq.html', 'how-it-works.html', 'contact.html', 'press.html', 'accountability-challenges.html',
    'step-challenge.html', 'blog.html', 'blog/huntz-vs-stickk.html', 'api/_lib/home-fallback.html'];
  for (const rel of pages) {
    const t = read(rel);
    const buttons = [...t.matchAll(/<a [^>]*href="https:\/\/apps\.apple\.com\/app\/id6802558635"[^>]*>(?:(?!<\/a>)[\s\S])*?<span>Download app<\/span><\/a>/g)].map((m) => m[0]);
    assert.ok(buttons.length >= 2, `${rel}: the nav (or closing) button and the drawer button`);
    for (const b of buttons) assert.match(b, /data-store-link=""/, `${rel}: ${b.slice(0, 60)}`);
    // The label and the App Store href stay in the HTML: no JavaScript, no change.
    assert.doesNotMatch(t, /<a [^>]*href="https:\/\/play\.google\.com[^>]*><svg[^>]*><path[^>]*><\/svg><span>Download app/);
  }
  // A button that says "App Store" or "Google Play" is not rewritten.
  assert.doesNotMatch(CLOSING, /data-store-link/);
});

// ------------------------------------------------------ the Android routine

const ROUTINE = [...home.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).filter((s) => s.includes('a[data-store-link]'));

/** Runs the page's NAV_JS script for a user agent against a stub DOM; returns the buttons' hrefs. */
function run(userAgent, source = ROUTINE[0]) {
  const buttons = [
    { href: APP, setAttribute(k, v) { if (k === 'href') this.href = v; } },
    { href: APP, setAttribute(k, v) { if (k === 'href') this.href = v; } },
  ];
  const context = {
    navigator: { userAgent },
    document: {
      getElementById: () => null,
      addEventListener() {},
      querySelectorAll: (sel) => (sel === 'a[data-store-link]' ? buttons : []),
    },
    addEventListener() {},
    window: {},
    innerWidth: 1200,
  };
  vm.runInNewContext(source, context);
  return buttons.map((b) => b.href);
}

test('Android routine: exactly one, in the shared NAV_JS script, nothing else sniffs the user agent', () => {
  assert.equal(ROUTINE.length, 1);
  assert.equal((ROUTINE[0].match(/navigator\.userAgent/g) || []).length, 1);
  assert.match(ROUTINE[0], /\/Android\/\.test\(navigator\.userAgent\)/);
  assert.ok(ROUTINE[0].includes(`'${PLAY}'`), 'PLAY_STORE_URL is emitted into the page JavaScript');
  assert.ok(ROUTINE[0].includes('data-hz-menu-btn'), 'it rides in the existing NAV_JS controller');
  assert.doesNotMatch(ROUTINE[0], /fetch\(|XMLHttpRequest|localStorage|document\.cookie|location\.|import\(|require\(/);
});

test('Android routine: an Android user agent rewrites the marked buttons to Google Play', () => {
  const ua = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';
  assert.deepEqual(run(ua), [PLAY, PLAY]);
});

test('Android routine: iPhone, Mac and Windows user agents keep the App Store link', () => {
  for (const ua of [
    'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36',
  ]) assert.deepEqual(run(ua), [APP, APP], ua);
});

test('Android routine: every page that carries NAV_JS carries the routine once (the auth page carries the marked nav pill and drawer link since 2026-12-26)', () => {
  for (const rel of ['index.html', 'about.html', 'faq.html', 'blog.html', 'blog/huntz-vs-stepbet.html', 'press.html', 'auth/callback.html', 'api/_lib/hunt-fallback.html']) {
    const t = read(rel);
    assert.equal((t.match(/querySelectorAll\('a\[data-store-link\]'\)/g) || []).length, 1, rel);
  }
});

test('auth/callback.html: the Android routine rewrites its nav pill and drawer link to Google Play, and the page carries exactly those two marked buttons', () => {
  const t = read('auth/callback.html');
  assert.equal((t.match(/data-store-link=""/g) || []).length, 2, 'nav pill and drawer link');
  const routine = [...t.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]).filter((s) => s.includes('a[data-store-link]'));
  assert.equal(routine.length, 1);
  const ua = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36';
  assert.deepEqual(run(ua, routine[0]), [PLAY, PLAY]);
  assert.deepEqual(run('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Mobile/15E148', routine[0]), [APP, APP]);
});

test('the other store links keep their label and their App Store href in the HTML (no JavaScript, no change)', () => {
  assert.match(home, new RegExp(`<a [^>]*href="${APP.replace(/[./]/g, '\\$&')}" data-store-link=""[^>]*>[\\s\\S]*?<span>Download app</span></a>`));
  assert.doesNotMatch(home, /<a [^>]*href="https:\/\/play\.google\.com[^>]*data-store-link/);
});

test('the Smart App Banner and the well-known files are untouched', () => {
  assert.match(home, /<meta name="apple-itunes-app" content="app-id=6802558635">/);
  assert.ok(fs.existsSync(path.join(ROOT, '.well-known')) || fs.existsSync(path.join(ROOT, 'apple-app-site-association')));
});

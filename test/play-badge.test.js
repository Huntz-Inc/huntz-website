'use strict';
// Tests for Google's "Get it on Google Play" badge, which sits beside Apple's
// in the home page's hero since Huntz went live on Google Play (2026-12-26:
// build/assemble.py's Google badge block). The closing section keeps its two
// accent store buttons; those are asserted in test/play-store.test.js.
//
//     npm test          (or: node --test "test/*.test.js")
//
// What Google asks of the badge (the Badges section of
// https://partnermarketinghub.withgoogle.com/brands/google-play/google-play/lockups-icons-badges/):
// the artwork exactly as supplied, a height of at least 28px on screen, clear
// space of a quarter of the badge height, a badge at least as large as any
// other store badge placed with it, and no recolouring or rescaling of any
// part of it. The tests below read the committed pages and assets, the same
// way build/check.py does, and take the numbers from the page's own CSS.

const test = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');

const ROOT = path.join(__dirname, '..');
const APP_STORE_URL = 'https://apps.apple.com/app/id6802558635';
const PLAY_URL = 'https://play.google.com/store/apps/details?id=ai.huntz.app';

/** The SHA-256 of the file Google's badge generator embeds, fetched 2026-12-26 (English, generic). */
const PLAY_BADGE_SHA256 = 'f72611e2df8e88204009fd896d05d5e8e83c77009c63943bbffa169559934849';
const APPLE_BADGE_SHA256 = 'a26fc5b38380272c92e9019a2eb8b45542a66814b3e2b203772db8904b9fb99f';

const html = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');
const assemblePy = fs.readFileSync(path.join(ROOT, 'build', 'assemble.py'), 'utf8');
const sourceBytes = fs.readFileSync(path.join(ROOT, 'build', 'source', 'google-play-badge-en.png'));

const sha256 = (buf) => crypto.createHash('sha256').update(buf).digest('hex');

/** The markup from one marker up to the next, both required to exist. */
function between(startMarker, endMarker, src = html) {
  const a = src.indexOf(startMarker);
  assert.notEqual(a, -1, `marker not found: ${startMarker}`);
  const b = src.indexOf(endMarker, a);
  assert.notEqual(b, -1, `marker not found after ${startMarker}: ${endMarker}`);
  return src.slice(a, b);
}

/** The PNG's chunks, read by hand so a swapped file cannot pass for the badge. */
function pngChunks(buf) {
  assert.ok(buf.subarray(0, 8).equals(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])), 'PNG signature');
  const chunks = [];
  let at = 8;
  while (at < buf.length) {
    const length = buf.readUInt32BE(at);
    chunks.push({ name: buf.toString('latin1', at + 4, at + 8), data: buf.subarray(at + 8, at + 8 + length) });
    at += 12 + length;
  }
  assert.equal(at, buf.length, 'no trailing bytes after the last chunk');
  return chunks;
}

// ----------------------------------------------------- the artwork, as supplied

test('badge source: build/source holds exactly the file Google supplied, pinned by SHA-256', () => {
  assert.equal(sourceBytes.length, 4904);
  assert.equal(sha256(sourceBytes), PLAY_BADGE_SHA256, 'the artwork must stay exactly as Google supplied it');
  assert.match(assemblePy, new RegExp(`PLAY_BADGE_SHA256 = "${PLAY_BADGE_SHA256}"`),
    'the generator pins the same hash, so the build stops if the file is edited');
  assert.match(assemblePy, /assert hashlib\.sha256\(PLAY_BADGE_BYTES\)\.hexdigest\(\) == PLAY_BADGE_SHA256/);
});

test('badge source: it is a 646 x 250 palette PNG with a tRNS chunk and exactly the five expected chunks', () => {
  const chunks = pngChunks(sourceBytes);
  assert.deepEqual(chunks.map((c) => c.name), ['IHDR', 'PLTE', 'tRNS', 'IDAT', 'IEND']);
  const ihdr = chunks[0].data;
  assert.equal(ihdr.readUInt32BE(0), 646, 'width');
  assert.equal(ihdr.readUInt32BE(4), 250, 'height');
  assert.equal(ihdr[8], 8, 'bit depth');
  assert.equal(ihdr[9], 3, 'colour type 3: palette');
});

test('badge asset: the page serves that very file, byte for byte, under a content-hashed name', () => {
  const served = fs.readdirSync(path.join(ROOT, 'assets')).filter((f) => /^google-play-badge\..*\.png$/.test(f));
  assert.deepEqual(served, [`google-play-badge.${PLAY_BADGE_SHA256.slice(0, 8)}.png`],
    'exactly one served copy, named for its hash, so no stale sibling lingers');
  const bytes = fs.readFileSync(path.join(ROOT, 'assets', served[0]));
  assert.ok(bytes.equals(sourceBytes), 'the served badge differs from the supplied artwork');
});

test('badge source: the generator names where the file came from, and when', () => {
  const at = assemblePy.indexOf('# Google\'s official "Get it on Google Play" badge');
  assert.notEqual(at, -1, 'the badge block comment was not found');
  const comment = assemblePy.slice(at, assemblePy.indexOf('PLAY_BADGE_SRC =', at));
  assert.match(comment, /https:\/\/play\.google\.com\/intl\/en_us\/badges\//);
  assert.match(comment, /https:\/\/partnermarketinghub\.withgoogle\.com\/brands\/google-play\/google-play\/lockups-icons-badges\//);
  assert.match(comment, /https:\/\/play\.google\.com\/intl\/en_us\/badges\/static\/images\/badges\/en_badge_web_generic\.png/);
  assert.match(comment, /2026-12-26/);
  assert.match(comment, /646 x 250/);
  assert.match(comment, /564 x 168/);
});

// ------------------------------------------------------------ where it appears

const HERO = between('<section id="hz-hero"', 'id="hz-phone"');
const CLOSING = between('<section id="cta"', '<footer');

const PLAY_LINK = `<a href="${PLAY_URL}" data-playstore-badge="" aria-label="Get it on Google Play">`
  + `<img src="/assets/google-play-badge.${PLAY_BADGE_SHA256.slice(0, 8)}.png" alt="Get it on Google Play" width="186" height="72"></a>`;
const APPLE_LINK = `<a href="${APP_STORE_URL}" data-appstore-badge="" aria-label="Download on the App Store">`
  + `<img src="/assets/app-store-badge-black.${APPLE_BADGE_SHA256.slice(0, 8)}.svg" alt="Download on the App Store" width="144" height="48"></a>`;

test('badge markup: the hero carries Google\'s badge exactly once, nowhere else on the page, as a plain link to the listing', () => {
  assert.equal(HERO.split(PLAY_LINK).length - 1, 1, 'hero');
  assert.equal(html.split(PLAY_LINK).length - 1, 1, 'and nowhere else on the page');
  assert.doesNotMatch(CLOSING, /data-playstore-badge/, 'the closing section keeps its accent pills');
  assert.equal((PLAY_LINK.match(/Get it on Google Play/g) || []).length, 2, 'accessible name and alt are Google\'s own wording');
  assert.match(assemblePy, /PLAY_BADGE_ALT = "Get it on Google Play"/);
});

test('badge markup: Apple\'s badge comes first, in the same data-store-badges row', () => {
  const row = between('<div data-store-badges=""', '</div>', HERO);
  assert.equal(row.split('<a ').length - 1, 2, 'the row holds the two badges and nothing else');
  assert.ok(row.indexOf(APPLE_LINK) !== -1 && row.indexOf(PLAY_LINK) !== -1);
  assert.ok(row.indexOf(APPLE_LINK) < row.indexOf(PLAY_LINK), 'Apple first, Google beside it');
  assert.match(row, /^<div data-store-badges="" style="display:flex;flex-wrap:wrap;align-items:center;gap:\d+px \d+px;animation:hzRise \.7s ease \.74s both">/);
});

test('badge markup: nothing is done to the artwork: no inline style, class, hover, active or transition on the link or the image', () => {
  assert.doesNotMatch(PLAY_LINK, /style|class|hover|active|transition|animation|filter|opacity|transform/i);
  const rules = html.split('\n').filter((l) => /^(\[data-playstore-badge\]|@media[^\n]*\[data-playstore-badge\])/.test(l));
  assert.deepEqual(rules, [
    '[data-playstore-badge]{display:inline-block;line-height:0;margin-left:-12px;outline-offset:-9px}',
    '[data-playstore-badge] img{display:block;height:72px;width:auto}',
    '@media (max-width:640px){[data-playstore-badge]{margin-left:-11px}[data-playstore-badge] img{height:66px}}',
  ]);
  for (const rule of rules) {
    assert.doesNotMatch(rule, /filter|opacity|transform|transition|animation|rotate|mix-blend|background|color|box-shadow|object-fit|clip|border-radius/i, rule);
  }
  assert.doesNotMatch(html, /\[data-playstore-badge\][^{]*:(hover|active|focus)\s*\{/, 'no state styling of the artwork');
});

// ------------------------------------------------------------------- the size

/** The numbers the page's own CSS carries, read with regexes. */
function cssNumbers() {
  const play = html.match(/\[data-playstore-badge\]\{display:inline-block;line-height:0;margin-left:(-?\d+)px;outline-offset:(-?\d+)px\}\n\[data-playstore-badge\] img\{display:block;height:(\d+)px;width:auto\}\n@media \(max-width:640px\)\{\[data-playstore-badge\]\{margin-left:(-?\d+)px\}\[data-playstore-badge\] img\{height:(\d+)px\}\}/);
  const apple = html.match(/\[data-appstore-badge\] img\{display:block;height:(\d+)px;width:auto\}\n@media \(max-width:640px\)\{\[data-appstore-badge\] img\{height:(\d+)px\}\}/);
  const gap = HERO.match(/data-store-badges="" style="display:flex;flex-wrap:wrap;align-items:center;gap:(\d+)px (\d+)px;/);
  assert.ok(play && apple && gap, 'the badge sizing rules and the row gap were not found');
  return {
    play: { desktop: Number(play[3]), phone: Number(play[5]) },
    margin: { desktop: Number(play[1]), phone: Number(play[4]) },
    apple: { desktop: Number(apple[1]), phone: Number(apple[2]) },
    rowGap: Number(gap[1]),
    columnGap: Number(gap[2]),
  };
}
// The file is 646 x 250; the badge itself is 564 x 168 at (41, 41).
const FILE_H = 250;
const BADGE_H = 168;
const MARGIN = 41;

test('badge size: visible height is at least Apple\'s at each breakpoint and far above Google\'s 28px minimum', () => {
  const n = cssNumbers();
  for (const bp of ['desktop', 'phone']) {
    const visible = (n.play[bp] * BADGE_H) / FILE_H;
    assert.ok(visible >= 28, `${bp}: ${visible}px is under Google's minimum`);
    assert.ok(visible >= n.apple[bp], `${bp}: ${visible}px is smaller than Apple's ${n.apple[bp]}px`);
  }
  assert.ok((72 * 168) / 250 >= 48 && (66 * 168) / 250 >= 44);
  assert.equal(n.play.desktop, 72);
  assert.equal(n.play.phone, 66);
  // The width follows from the height (width:auto) and the file's own 646:250 shape.
  assert.match(PLAY_LINK, /width="186" height="72"/);
  assert.ok(Math.abs(72 * (646 / 250) - 186) < 0.5);
});

// ------------------------------------------------------------------ clear space

test('badge clear space: side by side and stacked, every gap is at least a quarter of the badge height', () => {
  const n = cssNumbers();
  for (const bp of ['desktop', 'phone']) {
    // The file's own transparent margin at this height, cancelled in part by the negative left margin.
    const ownMargin = (n.play[bp] * MARGIN) / FILE_H;
    const visibleHeight = (n.play[bp] * BADGE_H) / FILE_H;
    const side = n.columnGap + ownMargin + n.margin[bp];
    assert.ok(side >= n.apple[bp] / 4, `${bp}: ${side}px beside Apple's badge, which wants ${n.apple[bp] / 4}px`);
    assert.ok(side >= visibleHeight / 4, `${bp}: ${side}px, Google wants ${visibleHeight / 4}px`);
    // The negative margin cancels the file's margin to within a pixel, so a wrapped badge lines up with Apple's.
    assert.ok(Math.abs(ownMargin + n.margin[bp]) < 1, `${bp}: left edges line up when the row wraps`);
    const stacked = n.rowGap + ownMargin;
    assert.ok(stacked >= n.apple[bp] / 4 && stacked >= visibleHeight / 4, `${bp}: ${stacked}px when stacked`);
  }
  assert.ok(Math.abs(n.columnGap + (72 * 41) / 250 - 12 - 13.8) < 0.05, 'the 13.8px of the generator comment');
  assert.match(HERO, /<p style="margin: 0 0 34px;/, 'the sub above the row ends 34px away');
});

// ------------------------------------------------------------- trademark credit

test('footer: both store trademark credit lines are present once each, in the bottom row', () => {
  const footer = between('<footer', '</footer>');
  for (const line of [
    'Apple, the Apple logo and App Store are trademarks of Apple Inc.',
    'Google Play and the Google Play logo are trademarks of Google LLC.',
  ]) {
    assert.equal(html.split(line).length - 1, 1, line);
    assert.ok(footer.includes(line), `${line} is in the footer`);
  }
  const credit = footer.match(/<span data-store-credit="" style="([^"]*)">([^<]*)<\/span>/);
  assert.ok(credit, 'the credit span');
  assert.match(credit[1], /font:500 11px 'Figtree',Arial,Helvetica,sans-serif;letter-spacing:\.06em;color:#6E6759/);
  assert.match(credit[1], /flex:1 1 100%/, 'full width under the (c) line');
  assert.ok(footer.indexOf('Not a bank, not a bookmaker') < footer.indexOf('data-store-credit'));
});

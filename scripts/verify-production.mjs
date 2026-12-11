// Live verification for the apex universal-link cutover.
//
//     node scripts/verify-production.mjs              full run
//     node scripts/verify-production.mjs --pre        skip apex checks (dashboard redirect still on)
//
// Run it three times around the cutover:
//   --pre   after deploying, while the Vercel domain redirect is still active.
//           Proves www is untouched, which is what rules out a redirect loop.
//   full    immediately after clearing "Redirect to" on huntz.ai.
//   full    any time later. Apple caches the association file for about a week
//           and cannot be invalidated, so if the domain redirect is ever
//           reintroduced, universal links break silently for days. This script
//           is the cheapest way to notice.
//
// Exit code is non-zero on any failure, so it can gate a rollback.

import publicHunts from '../api/_lib/public-hunts.js';

const APEX = 'https://huntz.ai';
const WWW = 'https://www.huntz.ai';
const APP_ID = 'JVTW9DH25L.ai.huntz.app';
const PREVIEW = process.env.HUNTZ_VERIFY_ORIGIN;
const PRE_ONLY = process.argv.includes('--pre') || Boolean(PREVIEW);
const siteFetch = (url, options) => fetch(PREVIEW && (url.startsWith(WWW) || url.startsWith(APEX))
  ? PREVIEW.replace(/\/$/, '') + new URL(url).pathname + new URL(url).search : url, options);

const failures = [];
const fail = (m) => { failures.push(m); console.log(`  FAIL  ${m}`); };
const pass = (m) => console.log(`  ok    ${m}`);

async function head(url, opts = {}) {
  const res = await siteFetch(url, { redirect: 'manual', headers: opts.headers || {} });
  return { status: res.status, location: res.headers.get('location'),
           type: res.headers.get('content-type'), res };
}

// --- the association file, on whichever host is being checked ---
async function checkAasa(origin, path) {
  const label = `${origin}${path}`;
  const r = await head(origin + path);
  if (r.status !== 200) return fail(`${label} returned ${r.status}, expected 200`);
  if (r.location) return fail(`${label} redirects to ${r.location}; Apple follows no redirects`);
  if (!(r.type || '').startsWith('application/json')) {
    fail(`${label} content-type is ${r.type}, expected application/json`);
  }
  let body;
  try { body = JSON.parse(await r.res.text()); }
  catch (e) { return fail(`${label} is not valid JSON: ${e.message}`); }
  const ids = body?.applinks?.details?.[0]?.appIDs;
  if (!Array.isArray(ids) || ids[0] !== APP_ID) {
    return fail(`${label} appIDs is ${JSON.stringify(ids)}, expected ["${APP_ID}"]`);
  }
  const credentialApps = body?.webcredentials?.apps;
  if (!Array.isArray(credentialApps) || credentialApps.length !== 1 || credentialApps[0] !== APP_ID) {
    return fail(`${label} webcredentials.apps is ${JSON.stringify(credentialApps)}, expected ["${APP_ID}"]`);
  }
  const comps = (body.applinks.details[0].components || []).map((c) => c['/']);
  for (const want of ['/hunt/*', '/hunt', '/auth/callback', '/mailbox/gmail-action/pair']) {
    if (!comps.includes(want)) fail(`${label} does not associate ${want}`);
  }
  pass(`${label} 200, no redirect, application/json, ${APP_ID}`);

  // Apple's fetcher IPs are unpublished, so a WAF or bot rule that answers a
  // non-browser agent with a challenge page breaks universal links while the
  // file still looks perfect in a browser.
  const bot = await head(origin + path, { headers: { 'user-agent': 'AASA-Bot/1.0' } });
  if (bot.status !== 200) fail(`${label} returns ${bot.status} to a non-browser user agent`);
  else pass(`${label} also 200 for a non-browser user agent`);
}

// --- Android Digital Asset Links, on whichever host is being checked ---
async function checkAssetLinks(origin) {
  const label = `${origin}/.well-known/assetlinks.json`;
  const r = await head(label);
  if (r.status !== 200) return fail(`${label} returned ${r.status}, expected 200`);
  if (r.location) return fail(`${label} redirects to ${r.location}; Google follows no redirects`);
  if (!(r.type || '').startsWith('application/json')) {
    fail(`${label} content-type is ${r.type}, expected application/json`);
  }
  let body;
  try { body = JSON.parse(await r.res.text()); }
  catch (e) { return fail(`${label} is not valid JSON: ${e.message}`); }
  const target = Array.isArray(body) ? body[0]?.target : null;
  if (target?.package_name !== 'ai.huntz.app') {
    return fail(`${label} package_name is ${target?.package_name}, expected ai.huntz.app`);
  }
  const prints = target.sha256_cert_fingerprints || [];
  if (!prints.some((f) => f.startsWith('9D:69:7D:F5'))) {
    return fail(`${label} is missing the Play app signing fingerprint (9D:69:7D:F5...)`);
  }
  pass(`${label} 200, no redirect, application/json, ai.huntz.app`);
}

// --- routes that must still serve normally on the canonical host ---
const MARKETING = ['/', '/how-it-works', '/accountability-challenges', '/faq', '/blog',
                   '/blog/best-accountability-apps-2026', '/blog/why-you-dont-achieve-your-goals',
                   '/about', '/contact', '/terms', '/privacy', '/sitemap.xml', '/robots.txt'];

async function main() {
  if (PREVIEW) {
    const access = await head(WWW + '/');
    const target = access.location ? new URL(access.location, PREVIEW) : null;
    if (access.status === 401 || access.status === 403 ||
        (target?.hostname === 'vercel.com' && target.pathname.startsWith('/sso-api'))) {
      throw new Error('Preview requires Vercel authentication. Deployment verification was not run.');
    }
  }
  console.log('\n== Gmail pairing fallback ==');
  for (const origin of PRE_ONLY ? [WWW] : [APEX, WWW]) {
    const r = await head(origin + '/mailbox/gmail-action/pair');
    if (r.status !== 200 || r.location) {
      fail(`${origin} Gmail pairing must serve 200 without redirect`);
      continue;
    }
    const html = await r.res.text();
    for (const [key, value] of [['cache-control', 'no-store'], ['referrer-policy', 'no-referrer'], ['x-robots-tag', 'noindex']]) {
      if (!(r.res.headers.get(key) || '').includes(value)) fail(`${origin} Gmail pairing missing ${key}: ${value}`);
    }
    if (!html.includes('huntz:///mailbox/gmail-action/pair?') || !html.includes('Open Huntz')) {
      fail(`${origin} Gmail pairing missing native handoff`);
    } else pass(`${origin} Gmail pairing fallback is live`);
  }
  console.log(`\n== canonical host (${WWW}) must be untouched ==`);
  for (const p of MARKETING) {
    const r = await head(WWW + p);
    if (r.status !== 200) fail(`${WWW}${p} returned ${r.status}, expected 200`);
    else if (r.location) fail(`${WWW}${p} redirects to ${r.location}; www must never redirect`);
  }
  if (!failures.length) pass(`${MARKETING.length} www routes 200 with no redirect (no loop)`);

  console.log('\n== the two new pages actually render on the canonical host ==');
  for (const p of ['/hunt', '/hunt/test-hunt', '/hunt/test-hunt?ref=REDACTED_TEST_TOKEN',
                   '/auth/callback', '/auth/callback?code=VERIFY_ONLY_CODE']) {
    const r = await head(WWW + p);
    if (r.status !== 200) fail(`${WWW}${p} returned ${r.status}, expected 200`);
    else if (r.location) fail(`${WWW}${p} redirects to ${r.location}`);
  }
  const wwwTok = await (await siteFetch(`${WWW}/hunt/test-hunt?ref=REDACTED_TEST_TOKEN`)).text();
  if (wwwTok.includes('REDACTED_TEST_TOKEN')) fail('the referral token appears in the rendered HTML');
  const wwwCb = await (await siteFetch(`${WWW}/auth/callback?code=VERIFY_ONLY_CODE`)).text();
  if (wwwCb.includes('VERIFY_ONLY_CODE')) fail('the auth code appears in the rendered HTML');
  if (!failures.length) pass('/hunt/<id> and /auth/callback render, with no secret in the bytes');

  console.log('\n== marketing canonicals and live Hunt sitemap ==');
  const sm = await (await siteFetch(`${WWW}/sitemap.xml`)).text();
  const locs = [...sm.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]);
  // Assert the properties, not a count. This script decides whether to roll back
  // a production change, so it must not cry wolf the next time a blog post ships.
  for (const required of ['/', ...MARKETING.filter((p) => !p.includes('.'))]) {
    if (!locs.includes(WWW + (required === '/' ? '/' : required))) {
      fail(`sitemap no longer lists ${required}`);
    }
  }
  const listed = await publicHunts.fetchPublicHunts();
  if (listed === null) fail('public Discover lookup failed; cannot verify live Hunt indexing');
  const eligible = new Set((listed || []).map((h) => APEX + '/hunt/' + encodeURIComponent(h.id)));
  for (const l of locs) {
    if (l.startsWith(APEX + '/hunt/')) {
      if (!eligible.has(l)) fail(`sitemap lists a Hunt absent from open public Discover: ${l}`);
    } else {
      if (!l.startsWith(WWW + '/')) fail(`sitemap lists a non-canonical url: ${l}`);
      if (/\/(hunt|auth|mailbox)(\/|$)/.test(l)) fail(`sitemap leaks an unindexed route: ${l}`);
    }
  }
  for (const url of eligible) {
    if (!locs.includes(url)) fail(`sitemap is missing open public Hunt: ${url}`);
    const page = await head(url);
    const html = await page.res.text();
    if (page.status !== 200 || page.location) fail(`${url} did not serve directly`);
    if (!html.includes(`<link rel="canonical" href="${url}">`)) fail(`${url} missing apex canonical`);
    if (!html.includes('name="robots" content="index, follow"')) fail(`${url} is not indexable`);
    if (!html.includes('data-hunt-detail') || !html.includes('data-hunt-open hidden')) fail(`${url} missing detail or iPhone button`);
    const json = html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)?.[1];
    try {
      const schema = JSON.parse(json);
      if (schema['@type'] !== 'Event' || !schema.name || !schema.organizer?.name ||
          !schema.startDate || !schema.image || !(Number(schema.offers?.price) >= 20)) fail(`${url} incomplete Hunt schema`);
    } catch { fail(`${url} has invalid or missing JSON-LD`); }
  }
  const landing = await (await siteFetch(WWW + '/')).text();
  const shareTitle = 'Huntz: Accountability Challenges With Real Money Stakes';
  for (const tag of [`<title>${shareTitle}</title>`,
    `<meta property="og:title" content="${shareTitle}">`,
    `<meta name="twitter:title" content="${shareTitle}">`,
    `<meta property="og:image" content="${WWW}/og-image.jpg?v=2">`]) {
    if (!landing.includes(tag)) fail(`homepage share metadata missing: ${tag}`);
  }
  const shareImage = await siteFetch(WWW + '/og-image.jpg?v=2');
  if (shareImage.status !== 200 || !shareImage.headers.get('content-type')?.startsWith('image/jpeg')) {
    fail('homepage share image must return 200 image/jpeg');
  } else pass('homepage share image is reachable');
  const rail = landing.split('<!-- HUNT_RAIL_START -->')[1]?.split('<!-- HUNT_RAIL_END -->')[0];
  if (rail === undefined) fail('homepage does not contain the live rail');
  else {
    const links = [...rail.matchAll(/data-hunt-link="" href="([^"]+)"/g)].map((m) => m[1]);
    if (links.length !== Math.min(5, eligible.size)) fail('homepage rail does not match Discover');
    for (const link of links) if (!eligible.has(link)) fail(`homepage card is not an open apex Hunt link: ${link}`);
  }
  if (!failures.length) pass(`sitemap and homepage verified against ${eligible.size} open public Hunts`);
  const home = await (await siteFetch(`${WWW}/about`)).text();
  if (!home.includes(`<link rel="canonical" href="${WWW}/about">`)) {
    fail('/about canonical is not the www url');
  } else pass('canonicals still point at the www host');

  console.log('\n== association file ==');
  await checkAasa(WWW, '/.well-known/apple-app-site-association');
  await checkAssetLinks(WWW);
  if (PRE_ONLY) {
    console.log('\n-- skipping production-only apex redirect checks --');
  } else {
    await checkAasa(APEX, '/.well-known/apple-app-site-association');
    await checkAasa(APEX, '/apple-app-site-association');
    await checkAssetLinks(APEX);

    console.log('\n== apex marketing still redirects to www (no duplicate content) ==');
    for (const p of ['/about', '/', '/faq', '/blog', '/how-it-works', '/terms']) {
      const r = await head(APEX + p);
      const want = WWW + p;
      if (r.status !== 308 && r.status !== 301) fail(`${APEX}${p} returned ${r.status}, expected 308`);
      else if (r.location !== want) fail(`${APEX}${p} redirects to ${r.location}, expected ${want}`);
    }
    if (!failures.length) pass('apex marketing routes still 308 to their www equivalent');

    console.log('\n== apex universal-link paths serve directly ==');
    for (const p of ['/hunt/test-hunt', '/hunt/test-hunt?ref=REDACTED_TEST_TOKEN', '/auth/callback']) {
      const r = await head(APEX + p);
      if (r.status !== 200) fail(`${APEX}${p} returned ${r.status}, expected 200`);
      else if (r.location) fail(`${APEX}${p} redirects to ${r.location}`);
      else pass(`${APEX}${p} 200`);
    }

    console.log('\n== apex serves what those pages load (its CSP self is the apex) ==');
    for (const p of ['/assets/fonts.601bc53b.css', '/favicon.ico', '/apple-touch-icon.png',
                     '/icon-192.png']) {
      const r = await head(APEX + p);
      if (r.location) fail(`${APEX}${p} redirects to ${r.location}; /auth/callback's CSP will refuse it`);
      else if (r.status !== 200) fail(`${APEX}${p} returned ${r.status}, expected 200`);
    }
    if (!failures.length) pass('apex serves the stylesheet and icons directly, no cross-origin hop');

    // The referral token must not survive into the page the browser renders.
    const withToken = await (await siteFetch(`${APEX}/hunt/test-hunt?ref=REDACTED_TEST_TOKEN`)).text();
    if (withToken.includes('REDACTED_TEST_TOKEN')) fail('the referral token appears in the rendered HTML');
    else pass('referral token absent from the rendered HTML');
    const cb = await (await siteFetch(`${APEX}/auth/callback?code=VERIFY_ONLY_CODE`)).text();
    if (cb.includes('VERIFY_ONLY_CODE')) fail('the auth code appears in the rendered HTML');
    else pass('auth code absent from the rendered HTML');
  }

  // What a device actually reads. iOS never fetches huntz.ai for this: it asks
  // Apple's CDN, which pulls the origin within about 24 hours and then caches
  // with no way to invalidate. A green origin therefore proves the file is
  // publishable, not that any phone can see it yet - so this is reported
  // separately, and only a WRONG cached file is treated as a failure.
  console.log('\n== what Apple\'s CDN is serving to devices ==');
  try {
    // The CDN is geo-distributed and propagates unevenly: while it is filling,
    // consecutive requests land on different nodes and alternate between 200 and
    // 404. One probe would report either answer at random, so probe until a node
    // that has the file answers, and only then judge the contents.
    let r = null;
    for (let i = 0; i < 12; i++) {
      r = await fetch(`https://app-site-association.cdn-apple.com/a/v1/huntz.ai`);
      if (r.status === 200) break;
      await new Promise((s) => setTimeout(s, 2500));
    }
    if (r.status === 200) {
      const body = await r.json();
      const ids = body?.applinks?.details?.[0]?.appIDs;
      const comps = (body?.applinks?.details?.[0]?.components || []).map((c) => c['/']);
      const credentialApps = body?.webcredentials?.apps;
      if (ids?.[0] !== APP_ID) {
        fail(`Apple's CDN is serving appIDs ${JSON.stringify(ids)}, expected ["${APP_ID}"] - ` +
             `devices will use this for about a week and it cannot be invalidated`);
      } else if (!['/hunt/*', '/hunt', '/auth/callback'].every((c) => comps.includes(c))) {
        fail(`Apple's CDN has a stale component list: ${JSON.stringify(comps)}`);
      } else if (credentialApps?.length !== 1 || credentialApps[0] !== APP_ID) {
        fail(`Apple's CDN has stale webcredentials apps: ${JSON.stringify(credentialApps)}`);
      } else {
        pass(`Apple's CDN is serving ${APP_ID} with ${comps.length} components`);
        if (!comps.includes('/mailbox/gmail-action/pair')) {
          console.log('  note  Apple CDN has not picked up Gmail pairing yet; browser fallback remains available.');
        }
      }
    } else {
      console.log(`  note  no CDN node answered with the file (last HTTP ${r.status}). ` +
                  `Apple fetches within ~24h and propagates unevenly; re-run later. ` +
                  `Universal links will not work on a device until it has.`);
    }
  } catch (e) {
    console.log(`  note  could not reach Apple's CDN: ${e.message}`);
  }

  console.log(failures.length ? `\nFAILED (${failures.length}) - check deployment and routing\n`
                              : '\nAll production checks passed.\n');
  process.exit(failures.length ? 1 : 0);
}

main().catch((e) => { console.error(e); process.exit(1); });

#!/usr/bin/env node
// Submit URLs to IndexNow (Bing, and through it DuckDuckGo, Yandex and the other
// participating engines). Google ignores IndexNow; use Search Console for Google.
//
//   node scripts/indexnow-submit.mjs                        # every <loc> of https://www.huntz.ai/sitemap.xml
//   node scripts/indexnow-submit.mjs --urls <a>,<b>         # only these URLs
//   node scripts/indexnow-submit.mjs --local                # the committed sitemap.xml in this repo
//   node scripts/indexnow-submit.mjs --dry-run              # print the payload, send nothing
//
// The key is the name of the <key>.txt ownership file at the repo root (written by
// build/assemble.py, served at https://www.huntz.ai/<key>.txt). It is public by design.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const HOST = 'www.huntz.ai';
const ENDPOINT = 'https://api.indexnow.org/indexnow';
const MAX_URLS = 10000;
const argv = process.argv.slice(2);
const flags = new Set(argv);
const urlsArg = argv.indexOf('--urls');

const keyFiles = readdirSync(ROOT).filter((f) => /^[0-9a-f]{32,64}\.txt$/.test(f));
if (keyFiles.length !== 1) throw new Error(`expected exactly one <32-64 hex>.txt key file at the repo root, found ${keyFiles.length}`);
const key = keyFiles[0].slice(0, -4);
if (readFileSync(join(ROOT, keyFiles[0]), 'utf8').trim() !== key) throw new Error('key file content does not match its name');

let urlList;
if (urlsArg !== -1) {
  urlList = (argv[urlsArg + 1] || '').split(',').map((u) => u.trim()).filter(Boolean);
} else {
  const sitemap = flags.has('--local')
    ? readFileSync(join(ROOT, 'sitemap.xml'), 'utf8')
    : await (async () => {
        const r = await fetch(`https://${HOST}/sitemap.xml`);
        if (!r.ok) throw new Error(`sitemap fetch failed: ${r.status}`);
        return r.text();
      })();
  urlList = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1].trim());
}
urlList = [...new Set(urlList.filter((u) => new URL(u).host === HOST))];
if (!urlList.length) throw new Error('no URLs to submit');
if (urlList.length > MAX_URLS) throw new Error(`${urlList.length} URLs exceeds the IndexNow limit of ${MAX_URLS}`);

const body = { host: HOST, key, keyLocation: `https://${HOST}/${key}.txt`, urlList };
if (flags.has('--dry-run')) {
  console.log(JSON.stringify({ endpoint: ENDPOINT, ...body }, null, 2));
  console.log(`IndexNow dry run: ${urlList.length} URLs`);
} else {
  const r = await fetch(ENDPOINT, {
    method: 'POST', headers: { 'content-type': 'application/json; charset=utf-8' }, body: JSON.stringify(body),
  });
  console.log(`IndexNow: ${urlList.length} URLs, HTTP ${r.status} ${r.statusText}`);
  if (r.status !== 200 && r.status !== 202) {
    console.error(await r.text());
    process.exit(1);
  }
}

'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { WWW_ORIGIN, CACHE_CONTROL, fetchPublicHunts, lastModified } = require('./_lib/public-hunts');
const { escapeHtml } = require('./hunt');

async function handle(req, res, deps = {}) {
  const base = deps.baseSitemap ?? fs.readFileSync(path.join(process.cwd(), 'api/_lib/sitemap-base.xml'), 'utf8');
  const hunts = await fetchPublicHunts(deps);
  // On failure serve only the marketing URLs. Never retain old Hunt URLs when
  // their enrollment or visibility can no longer be confirmed.
  const urls = (hunts || []).map((hunt) => {
    const mod = lastModified(hunt);
    return `  <url><loc>${escapeHtml(WWW_ORIGIN + '/hunt/' + encodeURIComponent(hunt.id))}</loc>` +
      (mod ? `<lastmod>${mod}</lastmod>` : '') + '</url>';
  }).join('\n');
  const xml = base.replace('</urlset>', () => (urls ? urls + '\n' : '') + '</urlset>');
  res.statusCode = 200;
  res.setHeader('Content-Type', 'application/xml; charset=utf-8');
  res.setHeader('Cache-Control', hunts === null ? 'no-store' : CACHE_CONTROL);
  res.end(xml);
}

module.exports = (req, res) => handle(req, res);
module.exports.handle = handle;

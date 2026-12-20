/* Run with Node. The generated document requires no server, libraries or CDN. */
const fs = require('node:fs');
const path = require('node:path');
const root = path.resolve(__dirname,'..');
const read = file=>fs.readFileSync(path.join(root,'src',file),'utf8').trim();
const scripts = ['analytics/trace.js','generator/market.js','locales/format.js',
                 'components/icons.js','components/groups.js','charts/curve.js','pages/overview.js',
                 'analytics/risk.js','pages/risk.js','analytics/intervals.js','analytics/execution.js','pages/execution.js','app.js'];
const code = 'const Grid='+JSON.stringify(JSON.parse(read('generator/grid.json')))+';\n'+
  'const Matches='+JSON.stringify(JSON.parse(read('generator/match.json')))+';\n'+
  [...scripts.slice(0,-1),'pages/grid.js','analytics/versions.js','pages/versions.js',
   'analytics/replay.js','pages/replay.js','analytics/report.js','pages/export.js',
   'analytics/cases.js','pages/cases.js','analytics/snapshot.js','pages/balance.js',
   'app.js'].map(read).join('\n;\n');
if (/<\/script/i.test(code)) throw Error('Unexpected markup');
const html = `<!doctype html>
<html lang="ru" data-theme="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>TradeScope · DEMO / SYNTHETIC DATA</title>
<style>${read('styles/base.css')}</style>
</head>
<body>
<div id="app"><p role="status">Загрузка / Loading…</p></div>
<dialog id="panel" aria-labelledby="dialog-title"></dialog>
<script>'use strict';(()=>{\n${code}\n})();</script>
</body></html>\n`;
const target = path.join(root,'dist','TradeScope-Demo.html');
if (process.argv.includes('--check')) {
  if (fs.readFileSync(target,'utf8')!==html) throw Error('Stale build');
} else {
  fs.mkdirSync(path.dirname(target),{recursive:true});
  fs.writeFileSync(target,html);
}
console.log('TradeScope-Demo.html',Buffer.byteLength(html),'bytes');

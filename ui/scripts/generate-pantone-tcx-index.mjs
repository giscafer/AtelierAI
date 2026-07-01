/**
 * Extract Pantone TCX code → hex index from pantone-tcx package bundle.
 * Run after upgrading pantone-tcx: npm run generate:pantone-index
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const bundlePath = path.resolve(__dirname, '../node_modules/pantone-tcx/dist/pantone-tcx.mjs');
const outPath = path.resolve(__dirname, '../src/data/pantone-tcx-index.json');

if (!fs.existsSync(bundlePath)) {
  console.error('Missing pantone-tcx. Run: npm install pantone-tcx');
  process.exit(1);
}

const source = fs.readFileSync(bundlePath, 'utf8');
const pattern = /\{name:"([^"]+)",hex:"(#[0-9A-Fa-f]{6})",tcx:"(\d{2}-\d{4})"\}/g;
const index = {};
let match;
while ((match = pattern.exec(source)) !== null) {
  index[match[3]] = { n: match[1], h: match[2].toUpperCase() };
}

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, JSON.stringify(index));

console.log(`Wrote ${Object.keys(index).length} Pantone TCX entries → ${outPath}`);

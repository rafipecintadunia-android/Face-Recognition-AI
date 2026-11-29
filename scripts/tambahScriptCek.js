const fs = require('fs');
const path = require('path');

const pkgPath = path.resolve(__dirname, '..', 'package.json');

if (!fs.existsSync(pkgPath)) {
  console.error('package.json tidak ditemukan:', pkgPath);
  process.exit(1);
}

const raw = fs.readFileSync(pkgPath, 'utf8');
const pkg = JSON.parse(raw);

pkg.scripts = pkg.scripts || {};
pkg.scripts.cek = 'node scripts/runModul.js';

fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + '\n', 'utf8');
console.log('Berhasil menambahkan script "cek" ke package.json.');

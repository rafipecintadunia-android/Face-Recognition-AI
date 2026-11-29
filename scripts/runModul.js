const path = require('path');
const { cekFileWajib, cekSisaShellDiHtml } = require('./cekProyek');

const rootDir = path.resolve(__dirname, '..');
const htmlPath = path.join(rootDir, 'index.html');

console.log('=== STATUS FILE PROYEK ===');
console.table(cekFileWajib(rootDir));

console.log('=== CEK SISA TAG SHELL DI INDEX.HTML ===');
console.log(cekSisaShellDiHtml(htmlPath));

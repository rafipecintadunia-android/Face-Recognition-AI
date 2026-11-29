const fs = require('fs');
const path = require('path');

function cekFileWajib(rootDir) {
  const targetFiles = ['index.html', 'package.json', 'package-lock.json'];
  return targetFiles.map((fileName) => {
    const fullPath = path.join(rootDir, fileName);
    const exists = fs.existsSync(fullPath);
    const size = exists ? fs.statSync(fullPath).size : 0;
    return { fileName, exists, size };
  });
}

function cekSisaShellDiHtml(htmlPath) {
  if (!fs.existsSync(htmlPath)) {
    return { ada: false, detail: 'index.html tidak ditemukan' };
  }
  const content = fs.readFileSync(htmlPath, 'utf8');
  const cocok = content.match(/cat <<|EOF/g);
  return {
    ada: Boolean(cocok),
    jumlah: cocok ? cocok.length : 0
  };
}

module.exports = {
  cekFileWajib,
  cekSisaShellDiHtml
};

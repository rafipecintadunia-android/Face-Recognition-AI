<?php
declare(strict_types=1);

$dbHost = getenv('DB_HOST') ?: 'localhost';
$dbUser = getenv('DB_USER') ?: 'root';
$dbPass = getenv('DB_PASS') ?: '';
$dbName = getenv('DB_NAME') ?: 'nama_database';

$conn = mysqli_connect($dbHost, $dbUser, $dbPass, $dbName);
if (!$conn) {
    http_response_code(500);
    exit('Koneksi database gagal: ' . htmlspecialchars(mysqli_connect_error(), ENT_QUOTES, 'UTF-8'));
}
mysqli_set_charset($conn, 'utf8mb4');

if ($_SERVER['REQUEST_METHOD'] !== 'POST' || !isset($_FILES['foto'])) {
    exit('Permintaan unggah tidak valid.');
}

$errCode = (int)($_FILES['foto']['error'] ?? UPLOAD_ERR_NO_FILE);
if ($errCode !== UPLOAD_ERR_OK) {
    exit('Gagal mengunggah file (kode error: ' . $errCode . ').');
}

$maxBytes = 2 * 1024 * 1024; // 2MB
$ukuran = (int)($_FILES['foto']['size'] ?? 0);
if ($ukuran <= 0 || $ukuran > $maxBytes) {
    exit('Ukuran file tidak valid atau melebihi batas maksimal 2MB.');
}

$fileTmp = (string)($_FILES['foto']['tmp_name'] ?? '');
if (!is_uploaded_file($fileTmp)) {
    exit('File sementara tidak valid.');
}

$finfo = new finfo(FILEINFO_MIME_TYPE);
$mimeType = $finfo->file($fileTmp) ?: '';
$mimeToExt = [
    'image/jpeg' => 'jpg',
    'image/png'  => 'png',
];

if (!isset($mimeToExt[$mimeType])) {
    exit('Ekstensi atau tipe file tidak diizinkan. Gunakan JPG atau PNG.');
}

$ekstensi = $mimeToExt[$mimeType];
$uploadDir = __DIR__ . DIRECTORY_SEPARATOR . 'uploads';
if (!is_dir($uploadDir) && !mkdir($uploadDir, 0775, true) && !is_dir($uploadDir)) {
    exit('Gagal membuat folder tujuan uploads/.');
}

$namaBaru = bin2hex(random_bytes(12)) . '.' . $ekstensi;
$tujuan = $uploadDir . DIRECTORY_SEPARATOR . $namaBaru;

if (!move_uploaded_file($fileTmp, $tujuan)) {
    exit('Gagal memindahkan file ke folder server.');
}

$stmt = mysqli_prepare($conn, 'INSERT INTO galeri (nama_file, ukuran_bytes) VALUES (?, ?)');
if (!$stmt) {
    @unlink($tujuan);
    exit('Gagal menyiapkan query database.');
}

mysqli_stmt_bind_param($stmt, 'si', $namaBaru, $ukuran);
if (!mysqli_stmt_execute($stmt)) {
    mysqli_stmt_close($stmt);
    @unlink($tujuan);
    exit('Gagal menyimpan nama file ke database.');
}
mysqli_stmt_close($stmt);

echo 'Foto berhasil diunggah dan disimpan: ' . htmlspecialchars($namaBaru, ENT_QUOTES, 'UTF-8');

# Modul & Fitur Kamera

Ringkasan fitur dan alur state kamera yang diadaptasi ke proyek:

* **State Holder (`CameraKStateHolder`):** Mengelola status kamera (`Idle`, `Starting`, `Ready`, `Interrupted(reason)`), izin akses (`rememberCameraKPermissionState`), dan siklus hidup layar (`STARTED`).
* **Kontrol Lensa & Media:** Mendukung *zoom*, *flash*/*torch*, ganti kamera depan/belakang, pengambilan foto, serta perekaman video dan penyimpanan ke galeri/file.
* **Plugin & Pengujian:** Mencakup plugin penyimpanan media/galeri, pemindai QR, OCR, *analyzer*, serta modul pengujian/benchmark.

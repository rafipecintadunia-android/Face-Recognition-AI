// Daftar modul proyek CameraCompose untuk referensi dan integrasi fitur kamera
export const CameraComposeModules = Object.freeze([
  ':cameraK-core',
  ':cameraK',
  ':cameraK-testing',
  ':Sample',
  ':ImageSaverPlugin',
  ':qrScannerPlugin',
  ':analyzerPlugin',
  ':ocrPlugin',
  ':ocrTessdata',
  ':cameraKScreenshotTests',
  ':camerak-bom',
  ':benchmark'
]);

export function hasCameraModule(moduleName) {
  return CameraComposeModules.includes(moduleName);
}

// Modul Kamera Terstruktur (gaya konfigurasi modul kamera multi-mode)
export const CameraModuleConfig = Object.freeze({
  moduleName: 'KameraComposeWebModule',
  version: '2.1.0',
  defaultFacing: 'user',
  defaultMode: 'FOTO',
  modes: ['FOTO', 'VIDEO', 'POTRET', 'PRO'],
  zoomSteps: [1, 2, 3],
  videoMimeCandidates: [
    'video/webm;codecs=vp8,opus',
    'video/webm',
    'video/mp4'
  ]
});

export function createCameraState() {
  return {
    mode: CameraModuleConfig.defaultMode,
    facingMode: CameraModuleConfig.defaultFacing,
    flashOn: false,
    zoomIndex: 0,
    isRecording: false,
    lastSavedFile: null
  };
}

export function nextZoomValue(currentIndex) {
  const steps = CameraModuleConfig.zoomSteps;
  const idx = (currentIndex + 1) % steps.length;
  return { index: idx, zoom: steps[idx] };
}

export function buildMediaFilename(prefix, facingMode, mode, ext) {
  const camTag = facingMode === 'environment' ? 'belakang' : 'depan';
  const modeTag = String(mode || 'foto').toLowerCase();
  return `${prefix}_${camTag}_${modeTag}_${Date.now()}.${ext}`;
}

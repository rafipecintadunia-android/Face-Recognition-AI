// Modul State & Fitur Kamera (terinspirasi struktur state holder & plugin Kamera)
export const CameraStateEnum = Object.freeze({
  IDLE: 'Idle',
  STARTING: 'Starting',
  READY: 'Ready',
  INTERRUPTED: 'Interrupted'
});

export const CameraCapabilities = Object.freeze({
  lensControl: ['zoom', 'flash', 'torch', 'front', 'back', 'ultra-wide', 'telephoto'],
  captureFeatures: ['photo-capture', 'video-recording', 'pause-resume', 'elapsed-time'],
  plugins: ['ImageSaverPlugin', 'qrScannerPlugin', 'ocrPlugin', 'analyzerPlugin'],
  states: [
    { state: CameraStateEnum.IDLE, meaning: 'Belum dimulai atau berhenti saat layar meninggalkan STARTED' },
    { state: CameraStateEnum.STARTING, meaning: 'Sedang membuka kamera' },
    { state: CameraStateEnum.READY, meaning: 'Kamera terbuka dan siap menjalankan perintah' },
    { state: CameraStateEnum.INTERRUPTED, meaning: 'Kamera ditahan sistem (panggilan atau multitasking)' }
  ]
});

export function createCameraHolderState(overrides = {}) {
  return {
    cameraState: CameraStateEnum.IDLE,
    interruptReason: null,
    allGranted: false,
    zoom: 1,
    torchEnabled: false,
    elapsedSeconds: 0,
    ...overrides
  };
}

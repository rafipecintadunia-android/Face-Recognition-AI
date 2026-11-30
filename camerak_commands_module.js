// Modul Perintah Kamera & Debug Logger (terinspirasi Commands & CameraKLogger pada pustaka Kamera)
export const CameraKLogger = {
  enabled: false,
  log(operation, outcome) {
    if (!this.enabled) return;
    console.info(`[CameraKLogger] op=${operation} outcome=${outcome}`);
  }
};

export function createCameraCommandController(state) {
  return {
    capture() {
      CameraKLogger.log('capture', 'ok');
      return { ok: true, action: 'capture', state };
    },
    setZoom(value) {
      const nextZoom = Math.max(1, Number(value) || 1);
      state.zoom = nextZoom;
      CameraKLogger.log('setZoom', `zoom=${nextZoom}`);
      return { ok: true, zoom: nextZoom };
    },
    cycleFlashMode() {
      const modes = ['OFF', 'AUTO', 'ON'];
      const idx = modes.indexOf(state.flashMode || 'OFF');
      state.flashMode = modes[(idx + 1) % modes.length];
      CameraKLogger.log('cycleFlashMode', state.flashMode);
      return { ok: true, flashMode: state.flashMode };
    },
    toggleTorch() {
      state.torchEnabled = !Boolean(state.torchEnabled);
      CameraKLogger.log('toggleTorch', state.torchEnabled ? 'on' : 'off');
      return { ok: true, torchEnabled: state.torchEnabled };
    },
    toggleLens() {
      state.lens = state.lens === 'BACK' ? 'FRONT' : 'BACK';
      CameraKLogger.log('toggleLens', state.lens);
      return { ok: true, lens: state.lens };
    },
    selectCamera(lens) {
      state.lens = lens || 'BACK';
      CameraKLogger.log('selectCamera', state.lens);
      return { ok: true, lens: state.lens };
    },
    startRecording(config = {}) {
      state.isRecording = true;
      state.videoConfig = config;
      CameraKLogger.log('startRecording', 'started');
      return { ok: true, isRecording: true };
    },
    stopRecording() {
      state.isRecording = false;
      CameraKLogger.log('stopRecording', 'stopped');
      return { ok: true, isRecording: false };
    }
  };
}

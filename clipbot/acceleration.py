"""Conservative runtime selection. GPU failures are retried on CPU only for speech."""
import logging
import gc
from .hardware import get_gpu_info

log = logging.getLogger(__name__)

def speech_devices(model, preference='auto'):
    if preference == 'cpu':
        return ['cpu']
    gpu = get_gpu_info()
    minimum = 5500 if model.startswith('large') else 3500 if model == 'medium' else 1800
    try:
        if int(gpu.get('memory_free_mib', 0)) >= minimum:
            import ctranslate2
            if ctranslate2.get_cuda_device_count() and 'int8_float16' in ctranslate2.get_supported_compute_types('cuda'):
                return ['cuda', 'cpu']
    except Exception:
        log.warning('CUDA probe failed', exc_info=True)
    return ['cpu']

def speech_retry(model, preference, attempt, check_cancel, progress):
    for device in speech_devices(model, preference):
        check_cancel()
        try:
            return attempt(device)
        except (RuntimeError, OSError):
            if device == 'cpu':
                raise
            check_cancel()
            log.warning('CUDA transcription failed; retrying on CPU', exc_info=True)
        gc.collect()
        progress('CUDA недоступна или не хватает VRAM — повтор на CPU')
    raise RuntimeError('No speech backend')

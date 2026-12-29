"""Conservative local model selection; no network or downloads during detection."""
from pathlib import Path
import shutil
import psutil
from .hardware import get_gpu_info
from .paths import MODELS_DIR

GIB = 1024**3

def choose_profile(ram, cores, disk, vram=0, driver=0):
    speech = 'base' if ram < 12 or cores < 4 or disk < 5 else 'small'
    if ram >= 24 and cores >= 8 and disk >= 10:
        speech = 'medium'
    if ram >= 48 and cores >= 12 and disk >= 15:
        speech = 'large-v3-turbo'
    preview = vram >= 6 and ram >= 16 and driver >= 580
    return dict(whisper_model_default=speech, preview_supported=preview,
                preview_quality='high' if vram >= 12 and ram >= 24 else 'standard',
                preview_model='base', preview_disk_ready=disk >= 24,
                analysis_mode='smart' if ram>=16 and disk>=8 and (vram>=4 or ram>=24) else 'fast',
                vision_model='qwen2.5vl:7b' if vram>=12 and ram>=24 else 'qwen2.5vl:3b',
                whisper_threads=max(1,min(10,cores-2)))

def detect_profile():
    gpu = get_gpu_info()
    ram = psutil.virtual_memory().total / GIB
    cores = psutil.cpu_count(logical=True) or 2
    disk = shutil.disk_usage(MODELS_DIR).free / GIB
    try:
        vram = int(gpu.get('memory_total_mib',0))/1024
        driver = int(gpu['driver'].split('.')[0])
    except (ValueError, KeyError, TypeError):
        vram = driver = 0
    result = choose_profile(ram,cores,disk,vram,driver)
    result['hardware_summary'] = f"{gpu['name']} · VRAM {vram:.1f} ГиБ · RAM {ram:.1f} ГиБ · CPU {cores} потоков · свободно {disk:.1f} ГиБ"
    return result

def apply_profile(config, profile):
    config.data.update(profile)
    config.data['hardware_profile_version'] = 1
    config.data['analysis_profile_version'] = 1
    config.save()

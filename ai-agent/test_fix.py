"""Test NVIDIA NIM is_available fix"""
import sys
sys.path.insert(0, '.')

from providers.nvidia_nim import NvidiaNimProvider
from config import CONFIG

cfg = next((c for c in CONFIG.providers if c and c.name == 'nvidia_nim'), None)
if cfg:
    p = NvidiaNimProvider(cfg)
    result = p.is_available()
    print(f"NVIDIA NIM is_available: {result}")
    print("FIX SUCCESSFUL!" if result else "FIX FAILED!")
else:
    print("NVIDIA NIM config not found")
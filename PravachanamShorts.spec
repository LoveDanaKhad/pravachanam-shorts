# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import copy_metadata, collect_data_files

datas = [('fonts', 'fonts'), ('ui', 'ui'), ('templates', 'templates'), ('C:/Users/User/AppData/Local/Programs/Python/Python311/Lib/site-packages/onnx_asr/preprocessors/data', 'onnx_asr/preprocessors/data')]
datas += copy_metadata('onnx-asr')
datas += collect_data_files('faster_whisper')  # Silero VAD assets for English ASR


a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['faster_whisper', 'ctranslate2'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='PravachanamShorts',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    contents_directory='_internal',
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='PravachanamShorts',
)

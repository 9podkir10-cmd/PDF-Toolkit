# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_all

onnx_datas, onnx_binaries, onnx_hidden = collect_all('onnxruntime')
trans_datas, trans_binaries, trans_hidden = collect_all('transformers')
fitz_datas, fitz_binaries, fitz_hidden = collect_all('fitz') 

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[
        ('dlls/libzbar-64.dll', '.'),
        ('dlls/libiconv.dll', '.'),
    ] + onnx_binaries + trans_binaries + fitz_binaries, 
    datas=[
        (r'assets', 'assets'),
    ] + onnx_datas + trans_datas + fitz_datas,
    hiddenimports=[
        'pytesseract',
        'onnxruntime',
        'transformers',
        'fitz', 
        'tokenizers',
    ] + onnx_hidden + trans_hidden + fitz_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['torch', 'tensorflow'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PDF-Toolkit',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=r'assets\icon.ico'
)

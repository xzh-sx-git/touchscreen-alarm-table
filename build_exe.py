#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a standalone EXE with PyInstaller.

Output: dist/昆仑触摸屏报警表生成器.exe
"""
import os, sys, subprocess, shutil

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

GUI_SCRIPT = os.path.join(SCRIPT_DIR, 'gui.py')
APP_ICON = os.path.join(SCRIPT_DIR, 'assets', 'icon.ico')

def build():
    print('=' * 60)
    print('PyInstaller build (PyArmor obfuscation disabled)')
    print('=' * 60)

    cmd = [
        sys.executable, '-m', 'PyInstaller',
        '--onefile', '--windowed',
        '--name', '昆仑触摸屏报警表生成器',
        '--icon', APP_ICON,
        '--paths', SCRIPT_DIR,
        # -- 标准库 --
        '--hidden-import', 'json',
        '--hidden-import', 'base64',
        '--hidden-import', 'argparse',
        '--hidden-import', 're',
        '--hidden-import', 'shutil',
        '--hidden-import', 'typing',
        '--hidden-import', 'collections',
        '--hidden-import', 'dataclasses',
        '--hidden-import', 'xml',
        '--hidden-import', 'pathlib',
        '--hidden-import', 'time',
        '--hidden-import', 'datetime',
        # -- 三方库 --
        '--hidden-import', 'PySide6',
        '--hidden-import', 'PySide6.QtWidgets',
        '--hidden-import', 'PySide6.QtCore',
        '--hidden-import', 'PySide6.QtGui',
        # -- 项目自身模块 --
        '--hidden-import', 'generate_baojin_xml',
        '--exclude-module', 'matplotlib',
        '--exclude-module', 'numpy',
        '--exclude-module', 'pandas',
        '--exclude-module', 'PIL',
        '--clean', '--noconfirm',
        GUI_SCRIPT,
    ]

    subprocess.check_call(cmd, cwd=SCRIPT_DIR)

    exe_path = os.path.join(SCRIPT_DIR, 'dist', '昆仑触摸屏报警表生成器.exe')
    size_mb = os.path.getsize(exe_path) / 1024 / 1024
    print(f'\nDone! EXE: {exe_path} ({size_mb:.1f} MB)')

    # 清理中间产物
    for d in [os.path.join(SCRIPT_DIR, 'build')]:
        if os.path.isdir(d):
            shutil.rmtree(d)
    spec = os.path.join(SCRIPT_DIR, '昆仑触摸屏报警表生成器.spec')
    if os.path.isfile(spec):
        os.remove(spec)
    print('清理完成 (build, spec)')

if __name__ == '__main__':
    build()

# SPDX-License-Identifier: GPL-2.0
# SPDX-FileCopyrightText: 2026 The LineageOS Project
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CHECK = 'wifi-vendor-dtim'
VENDOR_SRC = 'mindone/modules/wlan_drv_gen4m_6789/os/linux/gl_vendor.c'
VENDOR_HDR = 'mindone/modules/wlan_drv_gen4m_6789/os/linux/include/gl_vendor.h'
INIT_SRC = 'mindone/modules/wlan_drv_gen4m_6789/os/linux/gl_init.c'
FLAGS = ['cc', '-std=gnu11', '-O2', '-g', '-Wall', '-Wextra', '-Werror',
         '-Wno-unused-function', '-Wno-unused-parameter', '-Wno-unused-variable',
         '-Wno-unused-but-set-variable', '-Wno-sign-compare',
         '-fsanitize=address,undefined', '-fno-sanitize-recover=all']


def fail(msg):
    raise SystemExit(f'{CHECK}: {msg}')


def extract(source, pattern):
    matches = list(re.finditer(pattern, source, re.S | re.M))
    if len(matches) != 1:
        fail(f'expected 1 match for {pattern}, got {len(matches)}')
    return matches[0].group(0)


def compile_and_run(work, name, code):
    c_path = work / f'{name}.c'
    bin_path = work / name
    c_path.write_text(code)
    res = subprocess.run(FLAGS + [str(c_path), '-o', str(bin_path)], capture_output=True, text=True, timeout=120)
    if res.returncode:
        fail(f'{name} failed to compile:\n{res.stdout}{res.stderr}')
    return subprocess.run([str(bin_path)], capture_output=True, text=True, timeout=120)


def main():
    parser = argparse.ArgumentParser(description='ASan/UBSan check for WIFI_SUBCMD_SET_DTIM_CONFIG handler')
    parser.add_argument('tree', type=Path)
    tree = parser.parse_args().tree.resolve()
    here = Path(__file__).resolve().parent / 'wifi-vendor-dtim'
    prelude = (here / 'prelude.c').read_text()
    cases = (here / 'cases.c').read_text()
    hdr = (tree / VENDOR_HDR).read_text()
    src = (tree / VENDOR_SRC).read_text()
    init = (tree / INIT_SRC).read_text()

    if 'WIFI_SUBCMD_SET_DTIM_CONFIG = 0x101E' not in hdr:
        fail('missing WIFI_SUBCMD_SET_DTIM_CONFIG = 0x101E in gl_vendor.h')
    if 'WIFI_ATTRIBUTE_DTIM_MULTIPLIER = 0x46' not in hdr:
        fail('missing WIFI_ATTRIBUTE_DTIM_MULTIPLIER = 0x46 in gl_vendor.h')
    if not re.search(
        r'\.vendor_id\s*=\s*GOOGLE_OUI,\s*\.subcmd\s*=\s*WIFI_SUBCMD_SET_DTIM_CONFIG'
        r'.*?\.doit\s*=\s*mtk_cfg80211_vendor_set_dtim_config'
        r'.*?\.policy\s*=\s*nla_parse_wifi_dtim,\s*\.maxattr\s*=\s*WIFI_ATTRIBUTE_DTIM_MAX',
        init, re.S,
    ):
        fail('missing or mismatched mtk_wlan_vendor_ops registration in gl_init.c')

    fn = extract(src, r'^int mtk_cfg80211_vendor_set_dtim_config\([^\n]*(?:\n.*?)*?^\}')

    with tempfile.TemporaryDirectory(prefix=CHECK + '-') as tmp:
        work = Path(tmp)
        res = compile_and_run(work, 'candidate', prelude + '\n' + fn + '\n' + cases)
        if res.returncode:
            fail(f'candidate failed:\n{res.stdout}{res.stderr}')
        print(res.stdout.rstrip())

        mutants = (
            ('drop-suspend-notify', 'if (prGlueInfo->fgIsInSuspendMode && wdev->netdev)', 'if (0)'),
            ('drop-clamp', 'if (u4Multiplier > 255)', 'if (0)'),
            ('drop-len-check', 'if (fgSeen || nla_len(attr) != sizeof(uint32_t))', 'if (0)'),
        )
        for name, before, after in mutants:
            if fn.count(before) != 1:
                fail(f'mutant {name} target count={fn.count(before)}')
            mres = compile_and_run(work, name, prelude + '\n' + fn.replace(before, after, 1) + '\n' + cases)
            if mres.returncode == 0:
                fail(f'mutant {name} survived')
            print(f'PASS mutant-killed {name}')
    print(f'{CHECK}: PASS (2000 fuzz inputs, {len(mutants)} mutants)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

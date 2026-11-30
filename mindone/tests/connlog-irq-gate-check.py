# SPDX-License-Identifier: GPL-2.0
# SPDX-FileCopyrightText: 2026 The LineageOS Project
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CHECK = 'connlog-irq-gate'
SRC = 'mindone/modules/wmt_drv/debug_utility/connsys_debug_utility.c'
READER_FILES = (
    'mindone/modules/wmt_chrdev_wifi/fw_log_wifi.c',
    'mindone/modules/bt_drv_connac1x/fw_log_bt.c',
    'mindone/modules/gps_drv_stp/fw_log_gps.c',
)
FLAGS = ['cc', '-std=gnu11', '-O2', '-g', '-Wall', '-Wextra', '-Werror',
         '-Wno-unused-function', '-Wno-unused-parameter', '-Wno-unused-variable',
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
    parser = argparse.ArgumentParser(description='ASan/UBSan state-machine check for CONN_LOG_IRQ gating')
    parser.add_argument('tree', type=Path)
    tree = parser.parse_args().tree.resolve()
    here = Path(__file__).resolve().parent / 'connlog-irq-gate'
    prelude = (here / 'prelude.c').read_text()
    cases = (here / 'cases.c').read_text()
    src = (tree / SRC).read_text()

    if 'EMI_WRITE32(gDev.virAddrEmiLogBase + 32, 0);' not in src:
        fail('initial EMI+32 state must be 0')
    if 'IRQF_NO_AUTOEN' in src:
        fail('IRQF_NO_AUTOEN must not be used on CONN_LOG_IRQ')
    for rf in READER_FILES:
        txt = (tree / rf).read_text()
        if 'connsys_log_reader_get();' not in txt or 'connsys_log_reader_put();' not in txt:
            fail(f'{rf} missing connsys_log_reader_get/put wiring')

    fns = '\n\n'.join((
        extract(src, r'^static irqreturn_t connlog_eirq_isr\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^static int connlog_eirq_init\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^static void connlog_eirq_deinit\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^static void connlog_sync_state_locked\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^void connsys_dedicated_log_set_log_mode\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^int connsys_dedicated_log_set_ap_state\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^void connsys_log_reader_get\([^\n]*\n\{(?:\n.*?)*?^\}'),
        extract(src, r'^void connsys_log_reader_put\([^\n]*\n\{(?:\n.*?)*?^\}'),
    ))

    with tempfile.TemporaryDirectory(prefix=CHECK + '-') as tmp:
        work = Path(tmp)
        res = compile_and_run(work, 'candidate', prelude + '\n' + fns + '\n' + cases)
        if res.returncode:
            fail(f'candidate failed:\n{res.stdout}{res.stderr}')
        print(res.stdout.rstrip())

        mutants = (
            ('add-no-autoen', 'irq_config->irq_flag, "CONN_LOG_IRQ"',
             'irq_config->irq_flag | IRQF_NO_AUTOEN, "CONN_LOG_IRQ"'),
            ('unconditional-work',
             'if (READ_ONCE(gDev.readers_active))\n\t\tconnlog_do_schedule_work(true);',
             'connlog_do_schedule_work(true);'),
            ('skip-irq-clear',
             'if (gDev.irq_callback)\n\t\t(*gDev.irq_callback)();',
             '(void)irq;'),
            ('always-emi-on', 'want_emi = want_active && gDev.ap_awake;',
             'want_emi = gDev.ap_awake;'),
        )
        for name, before, after in mutants:
            if fns.count(before) != 1:
                fail(f'mutant {name} target count={fns.count(before)}')
            mres = compile_and_run(work, name, prelude + '\n' + fns.replace(before, after, 1) + '\n' + cases)
            if mres.returncode == 0:
                fail(f'mutant {name} survived')
            print(f'PASS mutant-killed {name}')
    print(f'{CHECK}: PASS ({len(mutants)} mutants)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

# SPDX-License-Identifier: GPL-2.0
# SPDX-FileCopyrightText: 2026 The LineageOS Project
import argparse
from pathlib import Path
import re
import subprocess
import sys
import tempfile

CHECK = 'gpu-qos-bw'
SRC = 'mindone/modules/mtk_gpu_qos/gpu_bm.c'
HDR = 'mindone/modules/include/drivers/gpu/mediatek/gpu_bm/gpu_bm.h'
FLAGS = ['cc', '-std=gnu11', '-g', '-Wall', '-Wextra', '-Werror',
         '-Wno-unused-function', '-Wno-unused-parameter', '-Wno-unused-variable',
         '-Wno-sign-compare', '-fsanitize=address,undefined', '-fno-sanitize-recover=all']

STUBS = r'''/* SPDX-License-Identifier: GPL-2.0 */
#ifndef GPU_QOS_BW_STUBS_H
#define GPU_QOS_BW_STUBS_H
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef unsigned long long phys_addr_t;
typedef long ssize_t;
typedef long loff_t;

#define __user
#define __init
#define __exit
#define EXPORT_SYMBOL(x)
#define MODULE_LICENSE(x)
#define MODULE_DESCRIPTION(x)
#define MODULE_AUTHOR(x)
#define arch_initcall(x)
#define module_exit(x)
#define IS_ENABLED(x) (x)
#define CONFIG_MTK_GPUFREQ_V2 1
#define CONFIG_MTK_DVFSRC 1
#define CONFIG_MTK_QOS_FRAMEWORK 0
#define TARGET_DEFAULT 0
#define pr_info(...) ((void)0)
#define pr_debug(...) ((void)0)
#define pr_warn_ratelimited(...) ((void)0)

typedef struct { int v; } atomic_t;
#define ATOMIC_INIT(x) { (x) }
static inline int atomic_read(const atomic_t *a) { return a->v; }
static inline void atomic_set(atomic_t *a, int v) { a->v = v; }
static inline int atomic_xchg(atomic_t *a, int v) { int o = a->v; a->v = v; return o; }

struct mutex { int locked; };
#define DEFINE_MUTEX(name) struct mutex name = { 0 }
static inline void mutex_lock(struct mutex *m) { assert(!m->locked); m->locked = 1; }
static inline void mutex_unlock(struct mutex *m) { assert(m->locked); m->locked = 0; }

struct work_struct { void (*fn)(struct work_struct *); };
struct delayed_work { struct work_struct work; };
#define DECLARE_WORK(n, f) struct work_struct n = { .fn = (f) }
#define DECLARE_DELAYED_WORK(n, f) struct delayed_work n = { .work = { .fn = (f) } }

struct device_node { int id; };
struct device { struct device_node *of_node; };
struct icc_path { int active; };
struct seq_file { int unused; };
struct inode { int unused; };
struct file { int unused; };
struct proc_dir_entry { int unused; };
struct proc_ops {
	int (*proc_open)(struct inode *, struct file *);
	ssize_t (*proc_read)(struct file *, char __user *, size_t, loff_t *);
	ssize_t (*proc_write)(struct file *, const char __user *, size_t, loff_t *);
	loff_t (*proc_lseek)(struct file *, loff_t, int);
	int (*proc_release)(struct inode *, struct file *);
};

static inline bool IS_ERR_OR_NULL(const void *p) { return !p || (unsigned long)p >= (unsigned long)-4095; }
static inline unsigned int readl(const void *p) { return *(const unsigned int *)p; }
static inline int seq_printf(struct seq_file *m, const char *fmt, ...) { (void)m; (void)fmt; return 0; }
static inline void seq_puts(struct seq_file *m, const char *s) { (void)m; (void)s; }
static inline int single_open(struct file *f, int (*show)(struct seq_file *, void *), void *d) { (void)f; (void)show; (void)d; return 0; }
static inline ssize_t seq_read(struct file *f, char __user *b, size_t c, loff_t *p) { (void)f; (void)b; (void)c; (void)p; return 0; }
static inline loff_t seq_lseek(struct file *f, loff_t o, int w) { (void)f; (void)o; (void)w; return 0; }
static inline int single_release(struct inode *i, struct file *f) { (void)i; (void)f; return 0; }
static inline unsigned long copy_from_user(void *to, const void __user *from, unsigned long n) { memcpy(to, from, n); return 0; }
static inline int kstrtoint(const char *s, unsigned int base, int *res) { *res = (int)strtol(s, NULL, (int)base); return 0; }
static inline struct proc_dir_entry *proc_mkdir(const char *n, struct proc_dir_entry *p) { static struct proc_dir_entry e; (void)n; (void)p; return &e; }
static inline struct proc_dir_entry *proc_create(const char *n, unsigned int m, struct proc_dir_entry *p, const struct proc_ops *ops) { static struct proc_dir_entry e; (void)n; (void)m; (void)p; (void)ops; return &e; }

struct icc_path *of_icc_get(struct device *dev, const char *name);
int icc_set_bw(struct icc_path *path, u32 avg_bw, u32 peak_bw);
void icc_put(struct icc_path *path);
u32 dvfsrc_get_required_opp_peak_bw(struct device_node *np, int index);
bool schedule_work(struct work_struct *work);
bool cancel_work_sync(struct work_struct *work);
bool schedule_delayed_work(struct delayed_work *dwork, unsigned long delay);
void mtk_get_gpu_loading(unsigned int *loading);
void mtk_register_gpu_power_change(const char *name, void (*cb)(int));
unsigned int gpufreq_get_cur_oppidx(int target);
int gpufreq_get_opp_num(int target);
#endif
'''

DRIVER = r'''/* SPDX-License-Identifier: GPL-2.0 */
#include "stubs.h"
#include "gpu_bm.h"

static struct icc_path stub_path;
static u32 stub_peak = 10200000;
static u32 cur_bw;
static int set_bw_calls;
static int put_calls;
static int sched_calls;
static unsigned int stub_loading;
static unsigned int stub_opp;
static int stub_opp_num = 38;
static void (*pwr_cb)(int);
static struct work_struct *pending_work;

struct icc_path *of_icc_get(struct device *dev, const char *name)
{
	assert(dev && strcmp(name, "gpu-perf-bw") == 0);
	stub_path.active = 1;
	return &stub_path;
}

int icc_set_bw(struct icc_path *path, u32 avg_bw, u32 peak_bw)
{
	assert(path == &stub_path && avg_bw == 0);
	cur_bw = peak_bw;
	set_bw_calls++;
	return 0;
}

void icc_put(struct icc_path *path)
{
	assert(path == &stub_path);
	put_calls++;
	stub_path.active = 0;
}

u32 dvfsrc_get_required_opp_peak_bw(struct device_node *np, int index)
{
	assert(np && index == 0);
	return stub_peak;
}

bool schedule_work(struct work_struct *work)
{
	sched_calls++;
	pending_work = work;
	return true;
}

bool cancel_work_sync(struct work_struct *work)
{
	if (pending_work == work)
		pending_work = NULL;
	return true;
}

bool schedule_delayed_work(struct delayed_work *dwork, unsigned long delay)
{
	(void)dwork;
	(void)delay;
	return true;
}

void mtk_get_gpu_loading(unsigned int *loading) { *loading = stub_loading; }
void mtk_register_gpu_power_change(const char *name, void (*cb)(int)) { (void)name; pwr_cb = cb; }
unsigned int gpufreq_get_cur_oppidx(int target) { (void)target; return stub_opp; }
int gpufreq_get_opp_num(int target) { (void)target; return stub_opp_num; }

static void flush_work(void)
{
	if (pending_work) {
		struct work_struct *w = pending_work;
		pending_work = NULL;
		w->fn(w);
	}
}

int main(void)
{
	struct v1_data v1 = { .version = 1 };
	struct device_node np = { .id = 1 };
	struct device dev = { .of_node = &np };

	MTKGPUQoS_setup(&v1, 0x7a000000ULL, sizeof(v1));
	assert(pwr_cb != NULL);
	MTKGPUQoS_ddr_bw_init(&dev);

	stub_opp = 0;
	stub_loading = 95;
	MTKGPUQoS_mode(0);
	flush_work();
	assert(cur_bw == 0);

	pwr_cb(1);
	flush_work();
	assert(cur_bw == 10200000);
	int calls_at_peak = set_bw_calls;

	MTKGPUQoS_mode(0);
	flush_work();
	assert(set_bw_calls == calls_at_peak);

	stub_loading = 30;
	MTKGPUQoS_mode(0);
	flush_work();
	assert(cur_bw == 0);

	stub_loading = 80;
	stub_opp = 25;
	MTKGPUQoS_mode(0);
	flush_work();
	assert(cur_bw == 0);

	stub_opp = 2;
	MTKGPUQoS_mode(0);
	flush_work();
	assert(cur_bw == 10200000);

	pwr_cb(0);
	flush_work();
	assert(cur_bw == 0);

	MTKGPUQoS_ddr_bw_term();
	assert(put_calls == 1 && cur_bw == 0);
	printf("PASS gpu-qos-bw\n");
	return 0;
}
'''


def build_and_run(work, name, src_text, hdr_text):
    unit = work / name
    unit.mkdir()
    (unit / 'stubs.h').write_text(STUBS)
    (unit / 'gpu_bm.h').write_text(hdr_text)
    (unit / 'gpu_bm.c').write_text(src_text)
    (unit / 'driver.c').write_text(DRIVER)
    fake = unit / 'fake'
    for inc in re.findall(r'^#include <([^>]+)>', src_text + '\n' + hdr_text, re.M):
        p = fake / inc
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch()
    objs = []
    for idx, fn in enumerate(('gpu_bm.c', 'driver.c')):
        obj = unit / f'{idx}.o'
        res = subprocess.run(FLAGS + ['-include', str(unit / 'stubs.h'), '-I', str(unit),
                                      '-I', str(fake), '-c', str(unit / fn), '-o', str(obj)],
                             capture_output=True, text=True, timeout=60)
        if res.returncode:
            raise RuntimeError(f'{name} compile {fn} failed:\n{res.stdout}{res.stderr}')
        objs.append(str(obj))
    binp = unit / 'bin'
    subprocess.run(['cc', '-fsanitize=address,undefined'] + objs + ['-o', str(binp)], check=True, timeout=60)
    return subprocess.run([str(binp)], capture_output=True, text=True, timeout=30)


def main():
    parser = argparse.ArgumentParser(description='Verify mtk_gpu_qos DVFSRC peak DDR BW voting and idle release')
    parser.add_argument('tree', type=Path)
    tree = parser.parse_args().tree.resolve()
    src = (tree / SRC).read_text()
    hdr = (tree / HDR).read_text()
    with tempfile.TemporaryDirectory(prefix='gpu-qos-bw-') as tmp:
        work = Path(tmp)
        res = build_and_run(work, 'actual', src, hdr)
        if res.returncode:
            raise SystemExit(f'{CHECK}: FAIL\n{res.stdout}{res.stderr}')
        print(res.stdout.rstrip())
        mutants = (
            ('drop-power-gate', 'atomic_read(&gpu_power_state) && gpu_bw_peak', 'gpu_bw_peak'),
            ('drop-util-gate', '&& loading >= GPU_DDR_BOOST_UTIL_PCT', ''),
            ('drop-poweroff-release', 'gpu_ddr_bw_request(0);\n\t\tif (gpu_info_buf)', 'if (gpu_info_buf)'),
        )
        for name, before, after in mutants:
            if src.count(before) != 1:
                raise SystemExit(f'{CHECK}: mutant {name} target count={src.count(before)}')
            mres = build_and_run(work, name, src.replace(before, after, 1), hdr)
            if mres.returncode == 0:
                raise SystemExit(f'{CHECK}: mutant {name} survived')
            print(f'PASS mutant-killed {name}')
    print(f'{CHECK}: PASS (1 suite, 3 mutants)')


if __name__ == '__main__':
    main()

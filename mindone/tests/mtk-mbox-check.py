# SPDX-License-Identifier: GPL-2.0
# SPDX-FileCopyrightText: 2026 The LineageOS Project
import argparse
from pathlib import Path
import re
import subprocess
import tempfile

CHECK = 'mtk-mbox'
SOURCE = 'mindone/modules/mtk_mbox_mailbox/mtk_mbox_mailbox.c'
DTSI = 'mindone/dts/mt6789.dtsi'
FLAGS = ['cc', '-std=gnu11', '-g', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function',
         '-Wno-unused-parameter', '-Wno-sign-compare',
         '-fsanitize=address,undefined', '-fno-sanitize-recover=all']

STUBS = r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint32_t u32;
typedef uint64_t u64;
typedef uint64_t resource_size_t;
typedef int irqreturn_t;

#define __iomem
#define EPROBE_DEFER 517
#define GFP_KERNEL 0
#define IRQ_NONE 0
#define IRQ_HANDLED 1
#define IRQF_NO_SUSPEND 0x4000
#define IRQF_TRIGGER_NONE 0
#define MAX_ERRNO 4095
#define IS_ERR_VALUE(x) ((unsigned long)(void *)(x) >= (unsigned long)-MAX_ERRNO)
#define ERR_PTR(err) ((void *)(long)(err))
#define PTR_ERR(ptr) ((long)(ptr))
#define IS_ERR(ptr) IS_ERR_VALUE((unsigned long)(ptr))
#define dev_err(dev, ...) ((void)(dev))
#define dev_info(dev, ...) ((void)(dev))
#define MODULE_DEVICE_TABLE(type, name)
#define MODULE_DESCRIPTION(d)
#define MODULE_LICENSE(l)
#define module_platform_driver(drv) static struct platform_driver *test_drv = &(drv)

struct device_node {
	int idx;
};

struct device {
	struct device_node *of_node;
	void *drvdata;
};

struct platform_device {
	struct device dev;
};

struct resource {
	resource_size_t start;
	resource_size_t end;
};

static inline resource_size_t resource_size(const struct resource *res)
{
	return res->end - res->start + 1;
}

struct of_device_id {
	const char *compatible;
	const void *data;
};

struct device_driver {
	const char *name;
	const struct of_device_id *of_match_table;
};

struct platform_driver {
	int (*probe)(struct platform_device *);
	struct device_driver driver;
};

struct mbox_chan;
struct mbox_controller;

struct mbox_chan_ops {
	int (*send_data)(struct mbox_chan *chan, void *data);
	int (*startup)(struct mbox_chan *chan);
	void (*shutdown)(struct mbox_chan *chan);
	bool (*last_tx_done)(struct mbox_chan *chan);
};

struct mbox_chan {
	struct mbox_controller *mbox;
	void *con_priv;
};

struct mbox_controller {
	struct device *dev;
	const struct mbox_chan_ops *ops;
	struct mbox_chan *chans;
	int num_chans;
	bool txdone_irq;
	bool txdone_poll;
	unsigned int txpoll_period;
};

typedef irqreturn_t (*irq_handler_t)(int, void *);

struct mock_state {
	u32 reg[2][4];
	u8 shmem[2][128];
	struct device_node shmem_nodes[2];
	resource_size_t shmem_size[2];
	int irqs[2];
	int fail_reg_idx;
	int fail_shmem_phandle_idx;
	int fail_shmem_addr_idx;
	int fail_ioremap_idx;
	int fail_req_irq;
	int fail_register;
	u64 counter;
	int irq_req_count;
	int irq_free_count;
	int last_irq_requested;
	irq_handler_t last_handler;
	void *last_irq_dev;
	int rx_cb_count;
	u32 last_rx_val;
	int node_puts;
	struct mbox_controller *registered;
	void *allocs[16];
	int nallocs;
};

static struct mock_state mock;

static void mock_reset(void)
{
	int i;

	for (i = 0; i < mock.nallocs; i++)
		free(mock.allocs[i]);
	memset(&mock, 0, sizeof(mock));
	mock.fail_reg_idx = -1;
	mock.fail_shmem_phandle_idx = -1;
	mock.fail_shmem_addr_idx = -1;
	mock.fail_ioremap_idx = -1;
	mock.shmem_size[0] = 128;
	mock.shmem_size[1] = 128;
	mock.shmem_nodes[0].idx = 0;
	mock.shmem_nodes[1].idx = 1;
	mock.irqs[0] = 276;
	mock.irqs[1] = 277;
	mock.counter = 0x1122334455667788ULL;
}

static inline void smp_mb(void) {}
static inline u64 __arch_counter_get_cntvct(void) { return mock.counter; }

static inline u32 readl_relaxed(const volatile void *addr)
{
	u32 v;

	memcpy(&v, (const void *)addr, sizeof(v));
	return v;
}

static inline void writel_relaxed(u32 v, volatile void *addr)
{
	memcpy((void *)addr, &v, sizeof(v));
}

static void *devm_kzalloc(struct device *dev, size_t size, int gfp)
{
	void *p = calloc(1, size);

	(void)dev;
	(void)gfp;
	if (p && mock.nallocs < 16)
		mock.allocs[mock.nallocs++] = p;
	return p;
}

static void *devm_platform_ioremap_resource(struct platform_device *pdev, unsigned int idx)
{
	(void)pdev;
	if ((int)idx == mock.fail_reg_idx)
		return ERR_PTR(-ENOMEM);
	assert(idx < 2);
	return mock.reg[idx];
}

static struct device_node *of_parse_phandle(const struct device_node *np, const char *name, int idx)
{
	(void)np;
	assert(!strcmp(name, "shmem"));
	if (idx == mock.fail_shmem_phandle_idx)
		return NULL;
	assert(idx >= 0 && idx < 2);
	return &mock.shmem_nodes[idx];
}

static int of_address_to_resource(struct device_node *np, int index, struct resource *r)
{
	(void)index;
	assert(np != NULL);
	if (np->idx == mock.fail_shmem_addr_idx)
		return -EINVAL;
	r->start = 0x10450000ULL + (u64)np->idx * 0x10000ULL;
	r->end = r->start + mock.shmem_size[np->idx] - 1;
	return 0;
}

static void of_node_put(struct device_node *np)
{
	assert(np != NULL);
	mock.node_puts++;
}

static void *devm_ioremap(struct device *dev, resource_size_t offset, resource_size_t size)
{
	int idx = offset >= 0x10460000ULL ? 1 : 0;

	(void)dev;
	(void)size;
	if (idx == mock.fail_ioremap_idx)
		return NULL;
	return mock.shmem[idx];
}

static int platform_get_irq(struct platform_device *pdev, unsigned int idx)
{
	(void)pdev;
	assert(idx < 2);
	return mock.irqs[idx];
}

static void platform_set_drvdata(struct platform_device *pdev, void *data)
{
	pdev->dev.drvdata = data;
}

static int devm_mbox_controller_register(struct device *dev, struct mbox_controller *mbox)
{
	int i;

	(void)dev;
	if (mock.fail_register)
		return mock.fail_register;
	for (i = 0; i < mbox->num_chans; i++)
		mbox->chans[i].mbox = mbox;
	mock.registered = mbox;
	return 0;
}

static int request_irq(unsigned int irq, irq_handler_t handler, unsigned long flags,
		       const char *name, void *dev)
{
	(void)flags;
	(void)name;
	if (mock.fail_req_irq)
		return mock.fail_req_irq;
	mock.irq_req_count++;
	mock.last_irq_requested = (int)irq;
	mock.last_handler = handler;
	mock.last_irq_dev = dev;
	return 0;
}

static void free_irq(unsigned int irq, void *dev)
{
	(void)irq;
	(void)dev;
	mock.irq_free_count++;
}

static void mbox_chan_received_data(struct mbox_chan *chan, void *mssg)
{
	(void)chan;
	mock.rx_cb_count++;
	mock.last_rx_val = *(u32 *)mssg;
}
'''

TESTS = r'''
static u32 shmem_u32(int ch, size_t off)
{
	u32 v;

	memcpy(&v, mock.shmem[ch] + off, sizeof(v));
	return v;
}

static void test_probe_and_xfer(void)
{
	struct device_node root = { 0 };
	struct platform_device pdev = { .dev = { .of_node = &root } };
	struct mbox_controller *mc;
	u32 payload = 0xdeadbeefU;

	mock_reset();
	assert(test_drv->probe(&pdev) == 0);
	mc = mock.registered;
	assert(mc != NULL);
	assert(mc->num_chans == 2);
	assert(mc->txdone_poll && !mc->txdone_irq && mc->txpoll_period == 1);
	assert(mock.node_puts == 2);

	assert(mc->ops->startup(&mc->chans[0]) == 0);
	assert(mock.irq_req_count == 1 && mock.last_irq_requested == 276);

	mock.reg[0][0] = 0;
	assert(mc->ops->last_tx_done(&mc->chans[0]));

	mock.counter = 0xAABBCCDD11223344ULL;
	assert(mc->ops->send_data(&mc->chans[0], &payload) == 0);
	assert(mock.reg[0][0] == 1);
	assert(!mc->ops->last_tx_done(&mc->chans[0]));
	assert(shmem_u32(0, T_SEND_OFFSET_H) == 0xAABBCCDDU);
	assert(shmem_u32(0, T_SEND_OFFSET_L) == 0x11223344U);

	mock.reg[0][1] = 0;
	mock.counter = 0x0102030405060708ULL;
	assert(mock.last_handler(276, mock.last_irq_dev) == IRQ_NONE);
	assert(mock.rx_cb_count == 0);
	assert(shmem_u32(0, T_IRQ_OFFSET_H) == 0);
	assert(shmem_u32(0, T_IRQ_OFFSET_L) == 0);

	mock.reg[0][1] = 0x5;
	mock.counter = 0xCAFEBABE12345678ULL;
	assert(mock.last_handler(276, mock.last_irq_dev) == IRQ_HANDLED);
	assert(mock.rx_cb_count == 1 && mock.last_rx_val == 0x5);
	assert(mock.reg[0][1] == 1);
	assert(shmem_u32(0, T_IRQ_OFFSET_H) == 0xCAFEBABEU);
	assert(shmem_u32(0, T_IRQ_OFFSET_L) == 0x12345678U);

	mock.reg[1][0] = 0;
	assert(mc->ops->send_data(&mc->chans[1], &payload) == 0);
	assert(mock.reg[1][0] == 1 && mock.reg[0][0] == 1);

	mc->ops->shutdown(&mc->chans[0]);
	assert(mock.irq_free_count == 1);
	mock_reset();
}

static void test_error_paths(void)
{
	struct device_node root = { 0 };
	struct platform_device pdev = { .dev = { .of_node = &root } };

	mock_reset();
	mock.fail_reg_idx = 1;
	assert(test_drv->probe(&pdev) == -ENOMEM);

	mock_reset();
	mock.fail_shmem_phandle_idx = 0;
	assert(test_drv->probe(&pdev) == -ENODEV);

	mock_reset();
	mock.fail_shmem_addr_idx = 1;
	assert(test_drv->probe(&pdev) == -EINVAL);

	mock_reset();
	mock.shmem_size[0] = 64;
	assert(test_drv->probe(&pdev) == -EINVAL);

	mock_reset();
	mock.fail_ioremap_idx = 1;
	assert(test_drv->probe(&pdev) == -ENOMEM);

	mock_reset();
	mock.irqs[1] = -EPROBE_DEFER;
	assert(test_drv->probe(&pdev) == -EPROBE_DEFER);

	mock_reset();
	mock.fail_register = -EBUSY;
	assert(test_drv->probe(&pdev) == -EBUSY);

	mock_reset();
	assert(test_drv->probe(&pdev) == 0);
	mock.fail_req_irq = -EBUSY;
	assert(mock.registered->ops->startup(&mock.registered->chans[0]) == -EBUSY);
	mock_reset();
}

int main(void)
{
	test_probe_and_xfer();
	test_error_paths();
	return 0;
}
'''

MUTATIONS = [
    ('missing shmem NULL check', 'if (!shmem) {', 'if (0) {'),
    ('missing shmem size check', 'if (size < MBOX_SHMEM_MIN_SIZE) {', 'if (0) {'),
    ('missing ioremap NULL check', 'if (!link->shmem)\n\t\t\treturn -ENOMEM;',
     'if (0)\n\t\t\treturn -ENOMEM;'),
    ('broken negative IRQ check', 'if (irq < 0)\n\t\t\treturn irq;',
     'if (!irq)\n\t\t\treturn -EINVAL;'),
    ('spurious IRQ clobbers timestamp',
     'val = readl_relaxed(link->base + INTR_CLR_OFS);\n\tif (!val)\n\t\treturn IRQ_NONE;',
     'tv = __arch_counter_get_cntvct();\n'
     '\twritel_relaxed((u32)(tv >> 32), link->shmem + T_IRQ_OFFSET_H);\n'
     '\tval = readl_relaxed(link->base + INTR_CLR_OFS);\n\tif (!val)\n\t\treturn IRQ_NONE;'),
]


def strip_includes(text):
    return re.sub(r'^#include <[^>]+>\n', '', text, flags=re.M)


def build_and_run(source_text, work, tag):
    c_path = work / (tag + '.c')
    bin_path = work / tag
    c_path.write_text(STUBS + '\n' + strip_includes(source_text) + '\n' + TESTS)
    comp = subprocess.run(FLAGS + [str(c_path), '-o', str(bin_path)], capture_output=True, text=True)
    if comp.returncode:
        return False, 'compile: ' + comp.stderr.strip().splitlines()[0]
    run = subprocess.run([str(bin_path)], capture_output=True, text=True)
    if run.returncode:
        return False, 'run: ' + (run.stderr.strip().splitlines()[-1] if run.stderr.strip() else str(run.returncode))
    return True, 'ok'


def check_dtsi(tree):
    text = (tree / DTSI).read_text()
    m = re.search(r'tinysys_mbox:\s*tinysys_mbox@10451000\s*\{(.*?)\n\t\};', text, re.S)
    if not m:
        raise SystemExit(CHECK + ': tinysys_mbox node missing from ' + DTSI)
    body = m.group(1)
    for required in ('compatible = "mediatek,tinysys_mbox";', 'shmem = <&scmi_tx_shmem &scmi_rx_shmem>;',
                     '#mbox-cells = <0x01>;'):
        if required not in body:
            raise SystemExit(CHECK + ': missing DT property: ' + required)


def main():
    parser = argparse.ArgumentParser(description='Verify mtk_mbox_mailbox probe, error paths, TX/RX, and DT contract.')
    parser.add_argument('tree', type=Path)
    args = parser.parse_args()
    tree = args.tree.resolve()
    check_dtsi(tree)
    source = (tree / SOURCE).read_text()
    if 'MODULE_DEVICE_TABLE(of, tinysys_mbox_of_ids);' not in source:
        raise SystemExit(CHECK + ': missing MODULE_DEVICE_TABLE')
    with tempfile.TemporaryDirectory(prefix='mtk-mbox-') as d:
        work = Path(d)
        ok, msg = build_and_run(source, work, 'real')
        if not ok:
            raise SystemExit(CHECK + ': real driver failed: ' + msg)
        for idx, (label, old, new) in enumerate(MUTATIONS):
            if source.count(old) != 1:
                raise SystemExit(CHECK + ': mutation does not match once: ' + label)
            ok, _ = build_and_run(source.replace(old, new, 1), work, 'mut%d' % idx)
            if ok:
                raise SystemExit(CHECK + ': mutation survived: ' + label)
    print('PASS %s: probe/xfer/error-paths + DT + %d mutations caught' % (CHECK, len(MUTATIONS)))


if __name__ == '__main__':
    main()

// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (C) 2021 MediaTek Inc.
 * Copyright (C) 2026 The LineageOS Project
 */

#include <asm/arch_timer.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/interrupt.h>
#include <linux/io.h>
#include <linux/kernel.h>
#include <linux/mailbox_controller.h>
#include <linux/mod_devicetable.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/platform_device.h>

#define MBOX_CHANS		2
#define MBOX_SHMEM_MIN_SIZE	128
#define T_SEND_OFFSET_H		(MBOX_SHMEM_MIN_SIZE - 16)
#define T_SEND_OFFSET_L		(MBOX_SHMEM_MIN_SIZE - 12)
#define T_IRQ_OFFSET_H		(MBOX_SHMEM_MIN_SIZE - 8)
#define T_IRQ_OFFSET_L		(MBOX_SHMEM_MIN_SIZE - 4)
#define INTR_SET_OFS		0x0
#define INTR_CLR_OFS		0x4

struct tinysys_mbox_link {
	int irq;
	void __iomem *base;
	void __iomem *shmem;
	resource_size_t shmem_size;
};

struct tinysys_mbox {
	struct tinysys_mbox_link links[MBOX_CHANS];
	struct mbox_chan chans[MBOX_CHANS];
	struct mbox_controller mbox;
};

static irqreturn_t tinysys_mbox_rx_interrupt(int irq, void *p)
{
	struct mbox_chan *chan = p;
	struct tinysys_mbox_link *link = chan->con_priv;
	u32 val;
	u64 tv;

	val = readl_relaxed(link->base + INTR_CLR_OFS);
	if (!val)
		return IRQ_NONE;

	tv = __arch_counter_get_cntvct();
	writel_relaxed((u32)(tv >> 32), link->shmem + T_IRQ_OFFSET_H);
	writel_relaxed((u32)tv, link->shmem + T_IRQ_OFFSET_L);
	writel_relaxed(1, link->base + INTR_CLR_OFS);
	mbox_chan_received_data(chan, &val);

	return IRQ_HANDLED;
}

static bool tinysys_mbox_last_tx_done(struct mbox_chan *chan)
{
	struct tinysys_mbox_link *link = chan->con_priv;

	return readl_relaxed(link->base + INTR_SET_OFS) == 0;
}

static int tinysys_mbox_send_data(struct mbox_chan *chan, void *data)
{
	struct tinysys_mbox_link *link = chan->con_priv;
	u64 tv;

	(void)data;
	smp_mb();
	tv = __arch_counter_get_cntvct();
	writel_relaxed((u32)(tv >> 32), link->shmem + T_SEND_OFFSET_H);
	writel_relaxed((u32)tv, link->shmem + T_SEND_OFFSET_L);
	writel_relaxed(1, link->base + INTR_SET_OFS);

	return 0;
}

static int tinysys_mbox_startup(struct mbox_chan *chan)
{
	struct tinysys_mbox_link *link = chan->con_priv;
	int ret;

	ret = request_irq(link->irq, tinysys_mbox_rx_interrupt,
			  IRQF_NO_SUSPEND | IRQF_TRIGGER_NONE,
			  "mtk_tinysys_mbox", chan);
	if (ret) {
		dev_err(chan->mbox->dev, "Unable to acquire IRQ %d: %d\n",
			link->irq, ret);
		return ret;
	}

	return 0;
}

static void tinysys_mbox_shutdown(struct mbox_chan *chan)
{
	struct tinysys_mbox_link *link = chan->con_priv;

	free_irq(link->irq, chan);
}

static const struct mbox_chan_ops tinysys_mbox_chan_ops = {
	.send_data = tinysys_mbox_send_data,
	.startup = tinysys_mbox_startup,
	.shutdown = tinysys_mbox_shutdown,
	.last_tx_done = tinysys_mbox_last_tx_done,
};

static int tinysys_mbox_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct tinysys_mbox *mbu;
	int err, i;

	mbu = devm_kzalloc(dev, sizeof(*mbu), GFP_KERNEL);
	if (!mbu)
		return -ENOMEM;

	for (i = 0; i < MBOX_CHANS; i++) {
		struct tinysys_mbox_link *link = &mbu->links[i];
		struct device_node *shmem;
		struct resource shmem_res;
		resource_size_t size;
		int irq;

		link->base = devm_platform_ioremap_resource(pdev, i);
		if (IS_ERR(link->base))
			return PTR_ERR(link->base);

		shmem = of_parse_phandle(dev->of_node, "shmem", i);
		if (!shmem) {
			dev_err(dev, "Missing shmem phandle %d\n", i);
			return -ENODEV;
		}
		err = of_address_to_resource(shmem, 0, &shmem_res);
		of_node_put(shmem);
		if (err) {
			dev_err(dev, "Failed to resolve shmem %d: %d\n", i, err);
			return err;
		}

		size = resource_size(&shmem_res);
		if (size < MBOX_SHMEM_MIN_SIZE) {
			dev_err(dev, "Shmem %d too small: %pa\n", i, &size);
			return -EINVAL;
		}

		link->shmem = devm_ioremap(dev, shmem_res.start, size);
		if (!link->shmem)
			return -ENOMEM;
		link->shmem_size = size;

		irq = platform_get_irq(pdev, i);
		if (irq < 0)
			return irq;
		link->irq = irq;

		mbu->chans[i].con_priv = link;
	}

	mbu->mbox.dev = dev;
	mbu->mbox.chans = mbu->chans;
	mbu->mbox.num_chans = MBOX_CHANS;
	mbu->mbox.ops = &tinysys_mbox_chan_ops;
	mbu->mbox.txdone_irq = false;
	mbu->mbox.txdone_poll = true;
	mbu->mbox.txpoll_period = 1;

	platform_set_drvdata(pdev, mbu);

	err = devm_mbox_controller_register(dev, &mbu->mbox);
	if (err) {
		dev_err(dev, "Failed to register mailbox controller: %d\n", err);
		return err;
	}

	return 0;
}

static const struct of_device_id tinysys_mbox_of_ids[] = {
	{ .compatible = "mediatek,tinysys_mbox" },
	{}
};
MODULE_DEVICE_TABLE(of, tinysys_mbox_of_ids);

static struct platform_driver tinysys_mbox_drv = {
	.probe = tinysys_mbox_probe,
	.driver = {
		.name = "mtk_tinysys_mbox",
		.of_match_table = tinysys_mbox_of_ids,
	},
};
module_platform_driver(tinysys_mbox_drv);

MODULE_DESCRIPTION("MediaTek Tinysys SCMI Mailbox Controller");
MODULE_LICENSE("GPL");

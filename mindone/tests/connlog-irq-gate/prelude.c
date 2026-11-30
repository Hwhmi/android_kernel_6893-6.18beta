/* SPDX-License-Identifier: GPL-2.0 */
/* SPDX-FileCopyrightText: 2026 The LineageOS Project */
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { int v; } atomic_t;
#define ATOMIC_INIT(x) { (x) }
static inline int atomic_read(const atomic_t *a) { return a->v; }
static inline void atomic_set(atomic_t *a, int v) { a->v = v; }

typedef struct { int locked; } spinlock_t;
typedef struct { int locked; } mutex_t;
#define DEFINE_MUTEX(name) static mutex_t name = { 0 }
static inline void mutex_lock(mutex_t *m) { m->locked++; }
static inline void mutex_unlock(mutex_t *m) { m->locked--; }
#define spin_lock_irqsave(l, f) do { (f) = 0; (l)->locked++; } while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(f); (l)->locked--; } while (0)
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define EXPORT_SYMBOL(x)

#define IRQF_NO_AUTOEN 0x00080000U
typedef int irqreturn_t;
#define IRQ_HANDLED 1

enum FW_LOG_MODE {
	PRINT_TO_KERNEL_LOG = 0,
	LOG_TO_FILE = 1,
};

typedef void (*CONNLOG_IRQ_CB)(void);

struct connlog_irq_config {
	unsigned int irq_num;
	unsigned int irq_flag;
	CONNLOG_IRQ_CB irq_callback;
};

struct connlog_dev {
	unsigned char *virAddrEmiLogBase;
	int conn2ApIrqId;
	bool eirqOn;
	bool active;
	bool wake_enabled;
	bool readers_active;
	bool ap_awake;
	spinlock_t irq_lock;
	CONNLOG_IRQ_CB irq_callback;
};

static atomic_t log_mode = ATOMIC_INIT(LOG_TO_FILE);
DEFINE_MUTEX(connlog_state_mutex);
static unsigned int g_open_readers;
static unsigned char g_emi_mem[64];
static struct connlog_dev gDev;

static unsigned int g_req_irq_flags;
static int g_irq_enable_depth;
static int g_wake_enable_depth;
static int g_free_irq_calls;
static int g_sched_work_calls;
static int g_clear_cb_calls;

static void EMI_WRITE32(unsigned char *addr, uint32_t val)
{
	memcpy(addr, &val, sizeof(val));
}

static uint32_t emi_ap_state(void)
{
	uint32_t val = 0;
	memcpy(&val, g_emi_mem + 32, sizeof(val));
	return val;
}

static irqreturn_t connlog_eirq_isr(int irq, void *arg);

static int request_irq(unsigned int irq, irqreturn_t (*handler)(int, void *),
		       unsigned long flags, const char *name, void *dev)
{
	(void)irq;
	(void)handler;
	(void)name;
	(void)dev;
	g_req_irq_flags = (unsigned int)flags;
	g_irq_enable_depth = (flags & IRQF_NO_AUTOEN) ? 0 : 1;
	return 0;
}

static void free_irq(unsigned int irq, void *dev)
{
	(void)irq;
	(void)dev;
	g_free_irq_calls++;
	g_irq_enable_depth = 0;
}

static void enable_irq(unsigned int irq)
{
	(void)irq;
	g_irq_enable_depth++;
}

static void disable_irq(unsigned int irq)
{
	(void)irq;
	g_irq_enable_depth--;
}

static int enable_irq_wake(unsigned int irq)
{
	(void)irq;
	g_wake_enable_depth++;
	return 0;
}

static int disable_irq_wake(unsigned int irq)
{
	(void)irq;
	g_wake_enable_depth--;
	return 0;
}

static void connlog_do_schedule_work(bool count)
{
	(void)count;
	g_sched_work_calls++;
}

static void stub_irq_clear(void)
{
	g_clear_cb_calls++;
}

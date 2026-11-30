/* SPDX-License-Identifier: GPL-2.0 */
/* SPDX-FileCopyrightText: 2026 The LineageOS Project */
#define CHECK(cond, msg) \
	do { \
		if (!(cond)) { \
			fprintf(stderr, "FAIL: %s\n", msg); \
			return 1; \
		} \
	} while (0)

int main(void)
{
	struct connlog_irq_config cfg = {
		.irq_num = 338,
		.irq_flag = 4,
		.irq_callback = stub_irq_clear,
	};

	memset(&gDev, 0, sizeof(gDev));
	memset(g_emi_mem, 0, sizeof(g_emi_mem));
	gDev.virAddrEmiLogBase = g_emi_mem;
	gDev.active = true;
	gDev.ap_awake = true;
	g_open_readers = 0;
	atomic_set(&log_mode, LOG_TO_FILE);

	CHECK(connlog_eirq_init(&cfg) == 0, "eirq_init failed");
	CHECK((g_req_irq_flags & IRQF_NO_AUTOEN) == 0,
	      "IRQ must stay enabled in GIC so CONN2AP_SW_IRQ is always cleared");
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 0,
	      "IRQ must start enabled and wake must start disabled");

	mutex_lock(&connlog_state_mutex);
	connlog_sync_state_locked();
	mutex_unlock(&connlog_state_mutex);
	CHECK(emi_ap_state() == 0 && g_irq_enable_depth == 1 &&
	      g_wake_enable_depth == 0 && !gDev.readers_active,
	      "idle boot with 0 readers must keep EMI+32=0, wake off, and IRQ enabled");

	g_sched_work_calls = 0;
	g_clear_cb_calls = 0;
	CHECK(connlog_eirq_isr(338, NULL) == IRQ_HANDLED, "idle ISR must return IRQ_HANDLED");
	CHECK(g_clear_cb_calls == 1 && g_sched_work_calls == 0,
	      "idle ISR must clear hardware CONN2AP_SW_IRQ without scheduling logDataWorker");

	CHECK(connsys_dedicated_log_set_ap_state(0) == 0, "suspend failed");
	CHECK(emi_ap_state() == 0 && g_irq_enable_depth == 1 && g_wake_enable_depth == 0,
	      "suspend idle failed");
	CHECK(connsys_dedicated_log_set_ap_state(1) == 0, "resume failed");
	CHECK(emi_ap_state() == 0 && g_irq_enable_depth == 1 && g_wake_enable_depth == 0,
	      "resume with 0 readers must keep EMI+32=0 and wake off");

	g_sched_work_calls = 0;
	g_clear_cb_calls = 0;
	connsys_log_reader_get();
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 1 && emi_ap_state() == 1 &&
	      gDev.readers_active && g_sched_work_calls == 1 && g_clear_cb_calls == 0,
	      "first reader open must arm wake, EMI+32=1, and flush without touching CONNSYS MMIO");

	g_sched_work_calls = 0;
	g_clear_cb_calls = 0;
	CHECK(connlog_eirq_isr(338, NULL) == IRQ_HANDLED, "active ISR must return IRQ_HANDLED");
	CHECK(g_clear_cb_calls == 1 && g_sched_work_calls == 1,
	      "active ISR must schedule logDataWorker and clear hardware IRQ");

	connsys_log_reader_get();
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 1 && emi_ap_state() == 1,
	      "second reader open must not double-enable wake");

	CHECK(connsys_dedicated_log_set_ap_state(0) == 0, "suspend with reader failed");
	CHECK(emi_ap_state() == 0 && g_irq_enable_depth == 1 && g_wake_enable_depth == 1,
	      "suspend with reader must clear EMI+32=0 while keeping IRQ enabled");
	CHECK(connsys_dedicated_log_set_ap_state(1) == 0, "resume with reader failed");
	CHECK(emi_ap_state() == 1 && g_irq_enable_depth == 1 && g_wake_enable_depth == 1,
	      "resume with reader must restore EMI+32=1");

	connsys_log_reader_put();
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 1 && emi_ap_state() == 1,
	      "closing 1 of 2 readers must keep wake and EMI+32=1");

	g_clear_cb_calls = 0;
	connsys_log_reader_put();
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 0 && emi_ap_state() == 0 &&
	      !gDev.readers_active && g_clear_cb_calls == 0,
	      "closing last reader must disable wake and EMI+32=0 without masking IRQ or polling gated MMIO");

	connsys_log_reader_put();
	CHECK(g_open_readers == 0 && g_irq_enable_depth == 1 && g_wake_enable_depth == 0,
	      "underflow guard failed");

	connsys_dedicated_log_set_log_mode(PRINT_TO_KERNEL_LOG);
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 1 && emi_ap_state() == 1 &&
	      gDev.readers_active,
	      "PRINT_TO_KERNEL_LOG must arm wake and readers_active even with 0 readers");

	g_sched_work_calls = 0;
	g_clear_cb_calls = 0;
	CHECK(connlog_eirq_isr(338, NULL) == IRQ_HANDLED, "kernel-log ISR failed");
	CHECK(g_sched_work_calls == 1 && g_clear_cb_calls == 1,
	      "PRINT_TO_KERNEL_LOG ISR must schedule work and clear IRQ");

	connsys_dedicated_log_set_log_mode(LOG_TO_FILE);
	CHECK(g_irq_enable_depth == 1 && g_wake_enable_depth == 0 && emi_ap_state() == 0 &&
	      !gDev.readers_active,
	      "switching back to LOG_TO_FILE with 0 readers must disarm wake and EMI+32=0");

	connsys_log_reader_get();
	gDev.active = false;
	connlog_eirq_deinit();
	CHECK(g_wake_enable_depth == 0 && g_free_irq_calls == 1 && gDev.conn2ApIrqId == 0,
	      "deinit while armed must disable wake and free IRQ");
	CHECK(connlog_state_mutex.locked == 0 && gDev.irq_lock.locked == 0,
	      "locks must be balanced");

	printf("PASS connlog-irq-gate\n");
	return 0;
}

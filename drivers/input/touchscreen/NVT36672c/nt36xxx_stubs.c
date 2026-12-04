// SPDX-License-Identifier: GPL-2.0-only
/*
 * Stubs for the vendor's debug and production-test interfaces.
 *
 * nt36xxx_ext_proc.c and nt36xxx_mp_ctrlram.c provide /proc entries and the
 * factory test commands.  Neither is needed to use the touchscreen, and both
 * are written against the v4.14 proc and file_operations APIs, so they are left
 * out of the port and these take their place.  nt36xxx.c still calls them.
 *
 * tp_enable_doubleclick() lives in the vendor's own touch stack; the panel's
 * double-tap wake belongs to the display side and is not part of this port.
 */
#include <linux/types.h>
#include <linux/spi/spi.h>
#include <linux/notifier.h>

/* 6.18 -Wmissing-prototypes: stubs are called from nt36xxx.c */
int32_t nvt_extra_proc_init(void);
void nvt_extra_proc_deinit(void);
int32_t nvt_mp_proc_init(void);
void nvt_mp_proc_deinit(void);
int32_t nvt_test_data_proc_init(struct spi_device *client);
void nvt_test_data_proc_deinit(void);
void tp_enable_doubleclick(bool state);

/* 6.18 link: display-side symbols not built for LCD; provide safe no-ops */
int get_lockdown_info_for_nvt(unsigned char *plockdowninfo);
int mi_disp_register_client(struct notifier_block *nb);
int mi_disp_unregister_client(struct notifier_block *nb);

int32_t nvt_extra_proc_init(void) { return 0; }
void nvt_extra_proc_deinit(void) { }

int32_t nvt_mp_proc_init(void) { return 0; }
void nvt_mp_proc_deinit(void) { }

int32_t nvt_test_data_proc_init(struct spi_device *client) { return 0; }
void nvt_test_data_proc_deinit(void) { }

void tp_enable_doubleclick(bool state) { }

/* No lockdown data available in this port; leave buffer zeroed (=empty). */
int get_lockdown_info_for_nvt(unsigned char *plockdowninfo)
{
	return 0;
}

/* Touch works without DRM blank notifier on this LCD panel. */
int mi_disp_register_client(struct notifier_block *nb)
{
	return 0;
}
int mi_disp_unregister_client(struct notifier_block *nb)
{
	return 0;
}

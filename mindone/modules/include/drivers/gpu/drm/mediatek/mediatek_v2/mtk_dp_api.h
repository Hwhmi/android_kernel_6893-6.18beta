/* SPDX-License-Identifier: GPL-2.0 */
/*
 * Copyright (c) 2021 MediaTek Inc.
 */

#ifndef __DRTX_API_H__
#define __DRTX_API_H__


#if IS_ENABLED(CONFIG_DRM_MEDIATEK_DP)
int mtk_drm_dp_get_dev_info(struct drm_device *dev,
			void *data, struct drm_file *file_priv);
int mtk_drm_dp_audio_enable(struct drm_device *dev,
			void *data, struct drm_file *file_priv);
int mtk_drm_dp_audio_config(struct drm_device *dev,
			void *data, struct drm_file *file_priv);
int mtk_drm_dp_get_cap(struct drm_device *dev,
			void *data, struct drm_file *file_priv);
int mtk_drm_dp_get_info(struct drm_device *dev,
			struct drm_mtk_session_info *info);
void mtk_dp_get_dsc_capability(u8 *dsc_cap);
#else
#include <linux/errno.h>

static inline int mtk_drm_dp_get_dev_info(struct drm_device *dev,
			void *data, struct drm_file *file_priv)
{
	return -ENODEV;
}

static inline int mtk_drm_dp_audio_enable(struct drm_device *dev,
			void *data, struct drm_file *file_priv)
{
	return -ENODEV;
}

static inline int mtk_drm_dp_audio_config(struct drm_device *dev,
			void *data, struct drm_file *file_priv)
{
	return -ENODEV;
}

static inline int mtk_drm_dp_get_cap(struct drm_device *dev,
			void *data, struct drm_file *file_priv)
{
	return -ENODEV;
}

static inline int mtk_drm_dp_get_info(struct drm_device *dev,
			struct drm_mtk_session_info *info)
{
	return -ENODEV;
}

static inline void mtk_dp_get_dsc_capability(u8 *dsc_cap)
{
}
#endif
#endif


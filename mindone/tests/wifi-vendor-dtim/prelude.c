/* SPDX-License-Identifier: GPL-2.0 */
/* SPDX-FileCopyrightText: 2026 The LineageOS Project */
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u_int8_t;
#define FALSE 0
#define TRUE 1
#define ASSERT(x) do { (void)(x); } while (0)
#define DBGLOG(...) do {} while (0)
#define WIFI_ATTRIBUTE_DTIM_MULTIPLIER 0x46

struct nlattr {
	uint16_t nla_len;
	uint16_t nla_type;
};
#define NLA_ALIGNTO 4
#define NLA_ALIGN(len) (((len) + NLA_ALIGNTO - 1) & ~(NLA_ALIGNTO - 1))
#define NLA_HDRLEN ((int)NLA_ALIGN(sizeof(struct nlattr)))

static inline int nla_type(const struct nlattr *nla)
{
	return nla->nla_type & 0x3FFF;
}

static inline const void *nla_data(const struct nlattr *nla)
{
	return (const char *)nla + NLA_HDRLEN;
}

static inline int nla_len(const struct nlattr *nla)
{
	return (int)nla->nla_len - NLA_HDRLEN;
}

static inline int nla_ok(const struct nlattr *nla, int remaining)
{
	return remaining >= (int)sizeof(*nla) &&
	       nla->nla_len >= sizeof(*nla) &&
	       nla->nla_len <= remaining;
}

static inline const struct nlattr *nla_next(const struct nlattr *nla, int *remaining)
{
	unsigned int totlen = NLA_ALIGN(nla->nla_len);
	*remaining -= (int)totlen;
	return (const struct nlattr *)((const char *)nla + totlen);
}

#define nla_for_each_attr(pos, head, len, rem) \
	for (pos = head, rem = len; nla_ok(pos, rem); pos = nla_next(pos, &(rem)))

static inline uint32_t nla_get_u32(const struct nlattr *nla)
{
	uint32_t v;
	memcpy(&v, nla_data(nla), sizeof(v));
	return v;
}

struct WIFI_VAR {
	uint8_t ucHostMaxMdtim;
};
struct ADAPTER {
	struct WIFI_VAR rWifiVar;
};
struct GLUE_INFO {
	uint32_t u4ReadyFlag;
	u_int8_t fgIsInSuspendMode;
	struct ADAPTER *prAdapter;
};
struct net_device {
	int dummy;
};
struct wireless_dev {
	struct net_device *netdev;
};
struct wiphy {
	struct GLUE_INFO *glue;
};

#define WIPHY_PRIV(w, g) do { (g) = (w)->glue; } while (0)

static struct ADAPTER g_adapter;
static struct GLUE_INFO g_glue = {
	.u4ReadyFlag = 1,
	.fgIsInSuspendMode = 0,
	.prAdapter = &g_adapter,
};
static int g_notify_calls;
static uint8_t g_notify_mdtim;
static u_int8_t g_notify_suspend;

static void wlanNotifyFwSuspend(struct GLUE_INFO *prGlueInfo,
				struct net_device *prDev, u_int8_t fgSuspend)
{
	(void)prDev;
	g_notify_calls++;
	g_notify_suspend = fgSuspend;
	g_notify_mdtim = prGlueInfo->prAdapter->rWifiVar.ucHostMaxMdtim;
}

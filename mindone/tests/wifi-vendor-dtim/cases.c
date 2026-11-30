/* SPDX-License-Identifier: GPL-2.0 */
/* SPDX-FileCopyrightText: 2026 The LineageOS Project */
static uint32_t rng_state = 0x13572468U;

static uint32_t xorshift32(void)
{
	uint32_t x = rng_state;
	x ^= x << 13;
	x ^= x >> 17;
	x ^= x << 5;
	rng_state = x;
	return x;
}

#define CHECK(cond, msg) \
	do { \
		if (!(cond)) { \
			fprintf(stderr, "FAIL: %s\n", msg); \
			return 1; \
		} \
	} while (0)

int main(void)
{
	struct net_device ndev = { 0 };
	struct wireless_dev wdev = { .netdev = &ndev };
	struct wiphy wiphy = { .glue = &g_glue };
	uint8_t buf[16];
	struct nlattr *a = (struct nlattr *)buf;
	uint32_t v;
	size_t i;

	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, NULL, 8) == -EINVAL,
	      "NULL data must fail");
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 0) == -EINVAL,
	      "zero len must fail");

	for (int len = 1; len <= 7; len++) {
		uint8_t *small = calloc(1, (size_t)len);
		if (len >= 4) {
			struct nlattr *sa = (struct nlattr *)small;
			sa->nla_len = 8;
			sa->nla_type = WIFI_ATTRIBUTE_DTIM_MULTIPLIER;
		}
		CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, small, len) == -EINVAL,
		      "truncated attribute must fail");
		free(small);
	}

	memset(buf, 0, sizeof(buf));
	a->nla_len = 8;
	a->nla_type = 0x45;
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 8) == -EINVAL,
	      "missing DTIM attribute must fail");

	memset(buf, 0, sizeof(buf));
	a->nla_len = 8;
	a->nla_type = WIFI_ATTRIBUTE_DTIM_MULTIPLIER;
	v = 9;
	memcpy(buf + 4, &v, sizeof(v));
	g_glue.fgIsInSuspendMode = 0;
	g_notify_calls = 0;
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 8) == 0,
	      "valid multiplier=9 awake failed");
	CHECK(g_adapter.rWifiVar.ucHostMaxMdtim == 9 && g_notify_calls == 0,
	      "awake call must update ucHostMaxMdtim without notify");

	g_glue.fgIsInSuspendMode = 1;
	v = 9;
	memcpy(buf + 4, &v, sizeof(v));
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 8) == 0,
	      "valid multiplier=9 suspended failed");
	CHECK(g_adapter.rWifiVar.ucHostMaxMdtim == 9 && g_notify_calls == 1 &&
	      g_notify_suspend == 1 && g_notify_mdtim == 9,
	      "suspended call must re-notify firmware immediately");

	v = 500;
	memcpy(buf + 4, &v, sizeof(v));
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 8) == 0,
	      "clamped multiplier failed");
	CHECK(g_adapter.rWifiVar.ucHostMaxMdtim == 255 && g_notify_calls == 2 &&
	      g_notify_mdtim == 255,
	      "multiplier > 255 must clamp to 255");

	memcpy(buf + 8, buf, 8);
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 16) == -EINVAL,
	      "duplicate DTIM attribute must fail");

	g_glue.u4ReadyFlag = 0;
	CHECK(mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, buf, 8) == -EFAULT,
	      "not ready must return -EFAULT");
	g_glue.u4ReadyFlag = 1;

	for (i = 0; i < 2000; i++) {
		int dlen = (int)(xorshift32() % 24U);
		uint8_t *fbuf = malloc(dlen ? (size_t)dlen : 1);
		for (int j = 0; j < dlen; j++)
			fbuf[j] = (uint8_t)xorshift32();
		mtk_cfg80211_vendor_set_dtim_config(&wiphy, &wdev, fbuf, dlen);
		free(fbuf);
	}

	printf("PASS wifi-vendor-dtim\n");
	return 0;
}

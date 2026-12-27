"""The limits, and where each one comes from.

A rule is either a platform's own page (with its address) or our opinion, marked HOUSE.
Read on 27 December 2026. If a page has changed, please open an issue.
"""

HOUSE = "house rule (our opinion, no platform publishes a number)"

YT_SHORTS = "https://support.google.com/youtube/answer/15424877"
YT_ENCODING = "https://support.google.com/youtube/answer/1722171"
TIKTOK_MEDIA = "https://developers.tiktok.com/doc/content-posting-api-media-requirements"
INSTAGRAM_API = "https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media"
META_REELS = "https://www.facebook.com/business/ads-guide/update/video/instagram-reels"
WCAG_FLASHES = "https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold"

# length in seconds, frame rate, size in megabytes
PLATFORMS = {
    "youtube": {"name": "YouTube Shorts", "longest": 180, "shortest": 0, "fps": None, "megabytes": None, "source": YT_SHORTS},
    "tiktok": {"name": "TikTok", "longest": 600, "shortest": 0, "fps": (23, 60), "megabytes": 4096, "source": TIKTOK_MEDIA},
    "instagram": {"name": "Instagram Reels", "longest": 900, "shortest": 3, "fps": (23, 60), "megabytes": 300, "source": INSTAGRAM_API},
}

# Share of the picture that buttons, caption and account name can cover: top, bottom, left, right (Meta's advice for Reels)
COVERED = (0.14, 0.35, 0.06, 0.06)

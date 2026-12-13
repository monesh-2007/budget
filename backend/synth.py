"""Deterministic synthetic delivery results, used to seed campaigns that have no imported data."""
import random, re, zlib

COPY = ["Plain benefit line", "Social proof opener", "Countdown urgency", "Short demo clip", "Peer comparison"]
MARKETS = ["North", "South", "East"]

def synth(campaign_id):
    r = random.Random(zlib.crc32(campaign_id.encode()))
    n = re.sub(r"\D", "", campaign_id)
    ads = []
    for i in range(3):
        ad = {"id": f"ad_{n}{'abc'[i]}", "copy": r.choice(COPY), "ver": f"v{r.randint(1, 3)}",
              "note": "Required disclosure is cropped in the image" if r.random() > .72 else "Creative matches the approved copy",
              "cells": []}
        for j, m in enumerate(MARKETS[: 2 + (r.random() > .5)]):
            pending = i == 2 and j == 1          # a market whose results are still coming in
            spend = round(40 + r.random() * 80)
            out = int(2 + r.random() * 5) if pending else max(2, int(spend / (5 + r.random() * 9)))
            ad["cells"].append(dict(market=m, spend=spend, out=out, clicks=round(spend * (8 + r.random() * 20)),
                                    sec=round(2.5 + r.random() * 10.5, 1), pend=pending))
        ads.append(ad)
    return ads

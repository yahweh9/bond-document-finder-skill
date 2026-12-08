#!/usr/bin/env python3
"""Offline check of firds_lookup.summarize(): python3 tests/test_firds.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bond-document-finder", "scripts"))
from firds_lookup import summarize

# Two venues: an MTF that started trading before settlement, and the requested listing.
docs = [
    {"mic": "BTFE", "mrkt_trdng_start_date": "2026-11-30T00:00:00Z", "mrkt_issr_trdng_rqst_flag": "No",
     "publication_date": "2026-12-01", "gnr_full_name": "OLD", "bnd_maturity_date": "9999-12-31T00:00:00Z"},
    {"mic": "XLUX", "mrkt_trdng_start_date": "2026-12-07T00:00:00Z", "mrkt_issr_trdng_rqst_flag": "Yes",
     "publication_date": "2026-12-03", "gnr_full_name": "BMW 5 7/8 11/07/30", "lei": "L1",
     "bnd_nmnl_value_curr_code": "GBP", "bnd_maturity_date": "2030-11-07T00:00:00Z", "bnd_fixed_rate": "5.875"},
]
s = summarize(docs)
assert s["issue_date"] == "2026-12-07" and s["date_source"].startswith("listing"), s
assert s["venues"] == "XLUX*,BTFE", s["venues"]
assert s["name"] == "BMW 5 7/8 11/07/30" and s["ccy"] == "GBP" and s["coupon"] == "5.875", s

# No listing request anywhere: fall back to the earliest trade; floating coupon; perpetual.
docs = [{"mic": "BTFE", "mrkt_trdng_start_date": "2026-12-02T10:00:00Z", "publication_date": "x",
         "bnd_maturity_date": "9999-12-31T00:00:00Z", "bnd_fltng_rt_ndx_code": "STBO",
         "bnd_fltng_rt_ndx_trm_value": "3", "bnd_fltng_rt_ndx_trm_unit": "MNTH", "bnd_fltng_rate_bs_pnt_sprd": "50"}]
s = summarize(docs)
assert s["issue_date"] == "2026-12-02" and s["date_source"].startswith("first trade"), s
assert s["maturity"] == "PERP" and s["coupon"] == "STBO3M+50bp", s
print("ok")

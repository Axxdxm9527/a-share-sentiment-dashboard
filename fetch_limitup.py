# -*- coding: utf-8 -*-
"""手动构造 A 股代码范围，用通达信日K线遍历，重算今日涨停股与连板梯队（绕过 westock T-1 延迟）"""
import json, sys, io
from concurrent.futures import ThreadPoolExecutor
from pytdx.hq import TdxHq_API

SERVERS = [
    ('115.238.56.198', 7709),
    ('218.75.126.9', 7709),
    ('180.153.18.170', 7709),
    ('119.147.212.81', 7709),
    ('101.227.73.20', 7709),
    ('101.227.77.254', 7709),
    ('180.153.18.171', 7709),
    ('122.51.120.218', 7709),
]

def make_api():
    for ip, port in SERVERS:
        api = TdxHq_API()
        try:
            if api.connect(ip, port, time_out=8):
                return api
        except Exception:
            continue
    return None

def market_of(code):
    return 0 if (code.startswith('00') or code.startswith('30')) else 1

def ratio_of(code):
    if code.startswith('30') or code.startswith('688'):
        return 0.20
    return 0.10

def is_limitup_close(close, prev_close, ratio):
    if prev_close <= 0:
        return False
    limit = round(prev_close * (1 + ratio), 2)
    return close >= limit - 0.001

def build_codes():
    codes = []
    for i in range(1, 4000):
        codes.append('%06d' % i)
    for i in range(300001, 302000):
        codes.append(str(i))
    for i in range(600000, 606000):
        codes.append(str(i))
    for i in range(688001, 689000):
        codes.append(str(i))
    return codes

def process(api, codes):
    res = []
    zhaban = 0
    for code in codes:
        m = market_of(code)
        r = ratio_of(code)
        try:
            bars = api.get_security_bars(9, m, code, 0, 12)
        except Exception:
            continue
        if not bars or len(bars) < 2:
            continue
        today = bars[-1]
        yest = bars[-2]
        limit = round(yest['close'] * (1 + r), 2)
        if today['close'] >= limit - 0.001:
            days = 0
            for i in range(len(bars) - 1, 0, -1):
                if is_limitup_close(bars[i]['close'], bars[i - 1]['close'], r):
                    days += 1
                else:
                    break
            res.append({"code": code, "days": days})
        elif today['high'] >= limit - 0.001:
            zhaban += 1
    return res, zhaban

def main():
    codes = build_codes()
    N = 8
    chunks = [codes[i::N] for i in range(N)]
    results = []
    zhaban_total = 0

    def worker(ch):
        api = make_api()
        if not api:
            return [], 0
        r, z = process(api, ch)
        try:
            api.disconnect()
        except Exception:
            pass
        return r, z

    with ThreadPoolExecutor(max_workers=N) as ex:
        for r, z in ex.map(worker, chunks):
            results.extend(r)
            zhaban_total += z

    ladder = {"首板": 0, "2板": 0, "3板": 0, "4板": 0, "5板+": 0}
    for r in results:
        d = r['days']
        if d >= 5:
            ladder['5板+'] += 1
        elif d == 4:
            ladder['4板'] += 1
        elif d == 3:
            ladder['3板'] += 1
        elif d == 2:
            ladder['2板'] += 1
        else:
            ladder['首板'] += 1

    max_days = max([r['days'] for r in results], default=1)
    total = len(results)
    if total == 0:
        print(json.dumps({"error": "no limitup data, tdx servers unreachable, keep old result"}, ensure_ascii=False))
        return
    zhaban_rate = round(zhaban_total / (total + zhaban_total) * 100, 2) if (total + zhaban_total) > 0 else 0
    out = {"total": total, "ladder": ladder, "max_days": max_days,
           "炸板": zhaban_total, "炸板率": zhaban_rate,
           "list": sorted(results, key=lambda x: -x['days'])}
    with open('limitup_result.json', 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(json.dumps({"total": total, "max_days": max_days, "ladder": ladder,
                      "炸板": zhaban_total, "炸板率": zhaban_rate}, ensure_ascii=False))

if __name__ == '__main__':
    main()

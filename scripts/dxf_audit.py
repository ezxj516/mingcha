#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dxf_audit.py —— DWG/CAD 图件审查用 DXF 解析器（无第三方依赖）

前置：DWG 先用 libredwg 转 DXF
    dwg2dxf -y -o 图.dxf 图.dwg

用法：
    dxf_audit.py 图.dxf                    # 摘要：版本/单位/范围/图层/实体/文字/块引用
    dxf_audit.py --texts 图.dxf            # 导出全部文字注记（图签、注记、高程标值）
    dxf_audit.py --texts --layer 图例图签   # 只导某图层文字
    dxf_audit.py --blocks 图.dxf           # 块引用计数（图上到底摆了几个什么符号）
    dxf_audit.py --elev 图.dxf             # 高程点数值分布（层名需含 GCD 或 --layer）

设计要点（踩过的坑，别改）：
  1. DXF 严格两行一组（code / value）。必须成对读取；逐行游标复用会错位，
     把 group code 当成实体名，统计出 "100×861" 这种脏数。
  2. 中文注记是 GBK/cp936（$DWGCODEPAGE=ANSI_936），不是 UTF-8。
     按 utf-8 读会得到一屏乱码图层名。本脚本 utf-8 → gbk → big5 逐级降级。
  3. MTEXT 的正文 = code 3 分块 + code 1 末块，要拼接；只在 code 1 取会截断，
     两处都取会重复。
  4. CASS 自定义 SHX 编码的中文（图签"拟编/审核"栏的人名）读出来是
     \\U+0563\\U+02A1 这类码位，不是 Unicode，本脚本不负责还原——
     遇到就如实报"图签该栏为 CASS 私有字库编码，不可读"。
  5. 不要用 dwggrep 搜中文：它对 GBK 中文不可靠（图上确有的字搜不到）。
"""
import sys
import collections

ENCODINGS = ('utf-8', 'gbk', 'big5', 'latin-1')


def _dec(b):
    for enc in ENCODINGS:
        try:
            return b.decode(enc)
        except UnicodeDecodeError:
            continue
    return b.decode('latin-1', 'replace')


def pairs(path):
    """严格两行一组产出 (code:int, value:str)。"""
    with open(path, 'rb') as f:
        it = iter(f)
        while True:
            try:
                a = next(it)
            except StopIteration:
                return
            try:
                b = next(it)
            except StopIteration:
                return
            ca = a.strip()
            if not ca:
                continue          # 空 code 行：跳过，但已消费两行，不会错位
            try:
                code = int(ca)
            except ValueError:
                continue
            yield code, _dec(b.rstrip(b'\r\n')).strip()


def run(path):
    ver = units = None
    extmin = extmax = None
    hv = None
    section = None
    layers = []
    layer_pending = False
    ent = collections.Counter()
    ent_layer = collections.Counter()
    blocks = collections.Counter()          # INSERT 引用的块名
    cur = None
    cur_layer = ''
    cur_block = None
    texts = []                              # (type, layer, text)
    mbuf = []
    nblkdef = 0

    for code, v in pairs(path):
        if code == 0 and v == 'SECTION':
            section = '__pending__'; continue
        if code == 2 and section == '__pending__':
            section = v; continue
        if code == 0 and v == 'ENDSEC':
            section = None; continue

        if section == 'HEADER':
            if code == 9:
                hv = v
            elif hv == '$ACADVER' and code == 1:
                ver = v
            elif hv == '$INSUNITS' and code == 70:
                units = v
            elif hv == '$EXTMIN':
                if code == 10: extmin = [v, None, None]
                elif code == 20 and extmin: extmin[1] = v
                elif code == 30 and extmin: extmin[2] = v
            elif hv == '$EXTMAX':
                if code == 10: extmax = [v, None, None]
                elif code == 20 and extmax: extmax[1] = v
                elif code == 30 and extmax: extmax[2] = v

        elif section == 'TABLES':
            if code == 0:
                layer_pending = (v == 'LAYER')
            elif code == 2 and layer_pending:
                layers.append(v); layer_pending = False

        elif section == 'BLOCKS':
            if code == 0 and v == 'BLOCK':
                nblkdef += 1

        elif section == 'ENTITIES':
            if code == 0:
                if cur == 'MTEXT' and mbuf:
                    texts.append(('MTEXT', cur_layer, ''.join(mbuf)))
                elif cur == 'INSERT' and cur_block:
                    blocks[cur_block] += 1
                mbuf = []
                cur = v
                cur_layer = ''
                cur_block = None
                ent[v] += 1
            elif code == 8 and cur:
                cur_layer = v
                ent_layer[v] += 1
            elif cur == 'MTEXT' and code in (1, 3):
                mbuf.append(v)
            elif cur in ('TEXT', 'ATTRIB', 'ATTDEF') and code == 1:
                texts.append((cur, cur_layer, v))
            elif cur == 'INSERT' and code == 2:
                cur_block = v
    if cur == 'MTEXT' and mbuf:
        texts.append(('MTEXT', cur_layer, ''.join(mbuf)))
    elif cur == 'INSERT' and cur_block:
        blocks[cur_block] += 1

    return dict(ver=ver, units=units, extmin=extmin, extmax=extmax,
                layers=layers, ent=ent, ent_layer=ent_layer,
                texts=texts, blocks=blocks, nblkdef=nblkdef)


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def report(a, path):
    print('FILE:', path)
    print('  版本=%s  单位码=%s  块定义=%d  图层=%d  实体=%d  文字=%d' % (
        a['ver'], a['units'], a['nblkdef'], len(a['layers']),
        sum(a['ent'].values()), len(a['texts'])))
    lo, hi = a['extmin'], a['extmax']
    print('  EXTMIN=%s  EXTMAX=%s' % (lo, hi))
    if lo and hi:
        w = (_f(hi[0]) or 0) - (_f(lo[0]) or 0)
        h = (_f(hi[1]) or 0) - (_f(lo[1]) or 0)
        if abs(w) < 1e7 and abs(h) < 1e7:
            print('  图幅 ≈ %.1f × %.1f' % (w, h))
        else:
            print('  ⚠ 图幅异常（坐标量级 %g / %g），疑有飞点，需专门查' % (w, h))
    print('  图层:', ' | '.join(a['layers'][:40]))
    print('  实体 TOP:', ', '.join('%s×%d' % (t, n) for t, n in a['ent'].most_common(12)))
    print('  图层实体 TOP:', ', '.join('%s×%d' % (t, n) for t, n in a['ent_layer'].most_common(12)))
    if a['blocks']:
        print('  块引用 TOP:', ', '.join('%s×%d' % (t, n) for t, n in a['blocks'].most_common(15)))


def main(argv):
    mode = 'summary'
    layer = None
    files = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == '--texts':
            mode = 'texts'
        elif a == '--blocks':
            mode = 'blocks'
        elif a == '--elev':
            mode = 'elev'
        elif a == '--layer':
            i += 1
            layer = argv[i]
        elif a in ('-h', '--help'):
            print(__doc__)
            return 0
        else:
            files.append(a)
        i += 1
    if not files:
        print(__doc__)
        return 2

    for p in files:
        a = run(p)
        if mode == 'summary':
            print('=' * 72)
            report(a, p)
        elif mode == 'texts':
            sel = [(t, l, x) for t, l, x in a['texts'] if (layer is None or l == layer)]
            print('# %s  文字 %d 条%s' % (p, len(sel), '' if layer is None else '（层=%s）' % layer))
            for t, l, x in sel:
                print('[%s@%s] %s' % (t, l, x.replace('\n', ' ')))
        elif mode == 'blocks':
            print('# %s  块引用 %d 种' % (p, len(a['blocks'])))
            for b, n in a['blocks'].most_common():
                print('%8d  %s' % (n, b))
        elif mode == 'elev':
            vals = []
            for t, l, x in a['texts']:
                if layer is not None and l != layer:
                    continue
                if layer is None and 'GCD' not in l:
                    continue
                f = _f(x)
                if f is not None:
                    vals.append(f)
            if not vals:
                print('# %s  未取到高程值' % p)
            else:
                vals.sort()
                print('# %s  高程点 %d 个：min=%.2f  max=%.2f  中位=%.2f'
                      % (p, len(vals), vals[0], vals[-1], vals[len(vals) // 2]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

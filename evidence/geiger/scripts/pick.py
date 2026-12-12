import json, collections, sys
F = json.load(open('work/frames_idx.json'))
H = ['ISS_053EP_GEOLOG001_PRIME','ISS_074JA_JANUS001_CIRS','ISS_132PA_PANDOCLOS154_PRIME','ISS_125RG_GARCPROM001_PRIME','ISS_228AG_AEGAEON001_PIE','ISS_269RI_PROPCLOSU001_PIE']
L = ['ISS_059JA_GEOLOG001_PRIME','ISS_100RI_RETARMRLP002_PRIME','ISS_153HY_HYPERION001_PRIME','ISS_193MI_LOPHASE001_UVIS','ISS_211IA_ZEROPHASE001_PRIME']
pick = []
for grp, obs in (('high', H), ('low', L)):
    for o in obs:
        rs = sorted([r for r in F if r[6] == o], key=lambda r: r[7])
        step = max(1, len(rs)//30)
        for r in rs[::step][:30]: pick.append([grp] + r)
json.dump(pick, open('work/pick.json', 'w'))
print(len(pick), sorted({r[8][:8] for r in pick}))
print(collections.Counter((r[0], r[3]) for r in pick))

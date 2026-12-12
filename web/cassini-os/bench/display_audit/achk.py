import json,sys
def P(st):
    k,f,h,v,wh,msg=st.split('|',5); return dict(k=k,f=f,h=int(h),v=int(v),wh=wh,msg=msg)
def load(f): return [json.loads(l) for l in open(f)]
for test in sys.argv[1:]:
  print('#####',test)
  for w in ('base','fix'):
    for r in sorted(load(f'chk-{test}-{w}.jsonl'),key=lambda r:(r['i'],r.get('speed') or 0)):
      if r.get('error'): print(w,r['i'],'ERROR',r['error'][:100]); continue
      tl=[dict(t=e['t'],et=e['et'],**P(e['st'])) for e in r['tl']]
      t0=r.get('tJump') or r['tReady']
      if 'play' in test:
        # from the moment the clock enters the pass
        tin=next((e['t'] for e in tl if e['et'] is not None and e['et']>=r['et0']),None)
        # clock et samples only at state changes; approximate entry by first frame of the pass shown
        post=[e for e in tl if e['t']>=t0]
        fm=next((e for e in post if e['k']=='mosaic' and e['h']),None)
        ff=next((e for e in post if e['h'] and e['k']!='none' and e['et'] and e['et']>=r['et0']-5),None)
        blank=[e for e in post if e['v'] and not e['h'] and e['et'] and r['et0']<=e['et']<=r['et1']]
        kinds=[]
        for e in post:
            if e['h'] and (not kinds or kinds[-1]!=e['k']): kinds.append(e['k'])
        last=tl[-1]
        print(f"{w:4s} {r['i']:3d} x{r['speed']:<5d} firstFrame+{(ff['t']-t0) if ff else None} firstMosaic+{(fm['t']-t0) if fm else None} blankStates={len(blank)} {('blankmsg='+blank[0]['msg'][:30]) if blank else ''} seq={'>'.join(kinds)[:80]} end={last['k']} h={last['h']} {last['msg'][:30]}")
      else:
        post=[e for e in tl if e['t']>=t0]
        first=next((e for e in post if e['h'] and e['k']!='none'),None)
        fm=next((e for e in post if e['k']=='mosaic' and e['h']),None)
        kinds=[]
        for e in post:
            if e['h'] and (not kinds or kinds[-1]!=e['k']): kinds.append(e['k'])
        last=tl[-1]; msgs=sorted(set(e['msg'][:25] for e in post if not e['h'] and e['msg']))
        print(f"{w:4s} {r['i']:3d} first={first['k'] if first else None}+{(first['t']-t0) if first else None}ms mosaic+{(fm['t']-t0) if fm else None} seq={'>'.join(kinds)} end={last['k']} {last['f']} h={last['h']} msgs={msgs} 404s={sum(1 for m in r['mos'] if m['s']==404)}")

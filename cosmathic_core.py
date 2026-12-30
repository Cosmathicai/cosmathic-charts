# ==================== START COSMATHIC CORE ====================
from fastapi import HTTPException

def participation_state(price,previous,oi,old):
    import math
    if any(v is None or not math.isfinite(v) for v in (price,previous,oi,old)): return '—'
    return 'LB' if price>previous and oi>old else 'SB' if price<previous and oi>old else 'SC' if price>previous and oi<old else 'LU' if price<previous and oi<old else '—'

def energy_noon_offset(session_minutes):
    return ((session_minutes*45+499)//500)*5

def first_bridge(a,b,cutoff):
    import math
    aa={r['time']:r for r in a if r['time']+300<=cutoff}
    bb={r['time']:r for r in b if r['time']+300<=cutoff}
    for t in sorted(aa.keys() & bb.keys()):
        c,p=aa[t],bb[t]
        points=[r[k] for r in (c,p) for k in ('open','high','low','close')]
        if not all(math.isfinite(v) for v in points): continue
        lo=max(c['low'],p['low']); hi=min(c['high'],p['high'])
        if lo<=hi and sum(lo<=v<=hi for v in points)==6:
            h=max(c['high'],p['high']); l=min(c['low'],p['low'])
            return dict(start=t,high=h,low=l,levels={'BR HIGH':h,'BR LOW':l,**{f'BR U{i}':h*m for i,m in enumerate((1.2611,1.5,1.7389,2),1)},**{f'BR D{i}':l*m for i,m in enumerate((.7389,.5,.2611),1)}})
    return None

def sbp_math(refs):
    a,b=refs['CE'],refs['PE']; total=a['oi']+b['oi']
    if total<=0 or min(a['oi'],b['oi'])<0: raise HTTPException(502,'Invalid OI')
    value=sum((x['high']+x['low'])/2*x['oi'] for x in (a,b))/total
    return value,{k:value*m for k,m in [('U1',1.2611),('U2',1.5),('U3',1.7389),('U4',2),('D1',.7389),('D2',.5),('D3',.2611)]}

# ==================== START ADDITIONAL NATIVE CALCULATIONS ====================
def energy_read(rows,opening,end,noon_offset):
    rows={b['time']:b for b in rows if opening<=b['time']<end and b['time']+60<=end}
    def aggregate(t,n):
        a=[rows.get(t+i*60) for i in range(n)]
        if any(b is None for b in a): return None
        return (max(b['high'] for b in a)+min(b['low'] for b in a)+a[-1]['close'])/3
    return dict(me=aggregate(opening,3),ne=aggregate(opening+noon_offset*60,5),closes={t+240:rows[t+240]['close'] for t in range(opening,end-299,300) if t+240 in rows})

def energy_winner(a,b,noon,opening,noon_close):
    winner=0
    for t in sorted(a['closes'].keys() & b['closes'].keys()):
        phase=noon and t>=opening+noon_close-60
        if phase and t==opening+noon_close-60: winner=0
        if noon and not phase: continue
        av=a['ne' if phase else 'me']; bv=b['ne' if phase else 'me']
        if av is None or bv is None: continue
        ac,bc=a['closes'][t],b['closes'][t]
        if ac>av and bc<bv: winner=1
        elif bc>bv and ac<av: winner=-1
    return winner

def cipher_levels(today,target,session):
    bounds={2:(134.40,100.80),3:(112.35,84.30),4:(93.90,70.45),0:(78.50,58.90),1:(65.65,49.25)}
    if today.weekday() not in bounds: return dict(status='NO LEVELS',session=session)
    upper,lower=bounds[today.weekday()]; mid=(upper+lower)/2
    raw={'None':[], 'Prime Ratios':[upper*(1+r) for r in (1/7,2/7,3/7,2/3,1)], 'Range Expansion':[upper+(upper-lower)*i for i in range(1,8)], 'Cube Root':[upper*(1+6174**(1/3)/100)**i for i in range(1,6)]}[target]
    levels=dict(upper=upper,lower=lower,mid=mid,targets=raw)
    return (upper,lower,mid,levels)

def cipher_candidate(b,lower,upper,mid,best,side,contract):
    v=b['close']; cat=0 if lower<=v<=upper else 1 if v>upper and v>b['open'] and b['low']<=upper else 2 if v<lower and v<b['open'] and b['high']>=lower else -1
    if cat<0: return
    dist=abs(v-mid) if cat==0 else v-upper if cat==1 else lower-v
    if cat not in best[side] or dist<best[side][cat][0]: best[side][cat]=(dist,contract)
    return None

def cipher_pairs(best):
    def pair_for(a,b):
        return dict(CE=best['CE'][a][1],PE=best['PE'][b][1]) if a in best['CE'] and b in best['PE'] else None
    p1=pair_for(0,0); p2=pair_for(1,2); p3=pair_for(2,1)
    if p3 and (not p2 or best['CE'][2][0]+best['PE'][1][0]<best['CE'][1][0]+best['PE'][2][0]): p2=p3
    return p1,p2

def finder_grid(strikes,price):
    import math
    near=sorted(strikes,key=lambda x:abs(x-price))[:7]; near.sort()
    if len(near)<2: return {'status':'NO STRIKES'}
    from collections import Counter
    step=Counter(round(b-a,8) for a,b in zip(near,near[1:]) if b>a).most_common(1)[0][0]
    atm=math.floor(price/step+.5)*step
    return (step,atm)

def finder_candidate(premium,ref,best,side,strike,contract):
    diff=abs(premium-ref['sbp'])
    if side not in best or diff<best[side]['difference']:
        best[side]={'strike':strike,'premium':premium,'difference':diff,'contract':contract}
    return None
# ==================== END ADDITIONAL NATIVE CALCULATIONS ====================
# ==================== END COSMATHIC CORE ====================

# ==================== START FRONTEND NATIVE MATHEMATICS ====================
def native_trend(rows,n):
    out=[]; prev=None; hs=ls=0.0
    for i,b in enumerate(rows):
        hs+=b[1]; ls+=b[2]
        if i>=n:
            hs-=rows[i-n][1]; ls-=rows[i-n][2]
        if i<n-1: continue
        h=hs/n; l=ls/n; p=l if prev is None else prev
        prev=l if b[3]>p else h if b[3]<p else p
        out.append([b[0],prev,b[3]>=prev])
    return out

def native_cosmic_levels(planets,opening):
    import math
    vals=[]
    for a in planets[:10]:
        best=None
        for h in range(4):
            d=a+h*90; v=d+math.floor((opening-d)/360+0.5)*360
            if best is None or abs(v-opening)<abs(best-opening): best=v
        vals.append(best)
    return [max(vals),min(vals)]
# ==================== END FRONTEND NATIVE MATHEMATICS ====================

# ==================== START COSMIC CONFLUENCE ====================
def cosmic_confluence(planets, price):
    import math
    if price is None or not math.isfinite(price) or price <= 0:
        return None
    rows=sorted((a % 360,i) for i,a in enumerate(planets))
    if not rows: return None
    # Start after a circular gap larger than the orb, preserving ascending order
    # unless a cluster spans zero degrees.
    if rows[0][0]+360-rows[-1][0] <= 10:
        cuts=[i for i in range(len(rows)-1) if rows[i+1][0]-rows[i][0]>10]
        if cuts:
            k=cuts[-1]+1
            rows=rows[k:]+[(a+360,i) for a,i in rows[:k]]
    base=math.floor(price/360)*360
    levels=[base+a%360 for a in planets]
    clusters=[]; i=0
    while i<len(rows):
        j=i+1
        while j<len(rows) and rows[j][0]-rows[i][0]<=10: j+=1
        group=rows[i:j]
        if len(group)>=2:
            mean=sum(a for a,_ in group)/len(group)
            value=base+mean%360
            if value>0:
                clusters.append(dict(start=group[0][0]%360,span=group[-1][0]-group[0][0],angle=mean%360, members=[k for _,k in group],price=value,near=abs(value-price)<=10,distance=abs(value-price),in_zone=((price-group[0][0])%360)<=group[-1][0]-group[0][0]+1e-9))
        i=j
    return dict(levels=levels,clusters=clusters)
# ==================== END COSMIC CONFLUENCE ====================

# ==================== START ASCENDANT TREND ====================
def native_ascendant_trend(opening_price, opening_time, timestamps, latitude, longitude, closes=None):
    import math
    def asc(stamp):
        jd = stamp / 86400.0 + 2440587.5
        t = (math.floor(jd - 0.5) + 0.5 - 2451545.0) / 36525.0
        gmst = 280.46061837 + 360.98564736629 * (jd - 2451545.0) + 0.000387933*t*t - t*t*t/38710000.0
        a, lat, eps = map(math.radians, ((gmst+longitude)%360, latitude, 23.43929111))
        return (math.degrees(math.atan2(-math.cos(a), math.sin(eps)*math.tan(lat)+math.cos(eps)*math.sin(a)))+180)%360
    first = asc(opening_time)
    candidates = [(first+h+360*math.floor((opening_price-first-h)/360+0.5), h) for h in (0,90,180,270)]
    mapped, harmonic = min(candidates, key=lambda x: abs(x[0]-opening_price))
    previous, movement = first, 0.0
    rows = []
    # One degree maps to one price point, as in the existing opening geometry.
    # Only completed candle closes supplied by the chart can change the harmonic.
    # Each row uses that candle's original astronomical coordinate, not the last
    # candle's price or the screen angle. Preserve the previous harmonic state.
    if closes is not None and (len(closes)!=len(timestamps) or any(not math.isfinite(c) for c in closes)):
        raise ValueError('Invalid completed Ascendant closes')
    offset = 0
    for i, stamp in enumerate(timestamps):
        angle = asc(stamp)
        change = angle-previous
        if change < -180: change += 360
        elif change > 180: change -= 360
        movement += change
        base = mapped+movement
        if closes is None:
            # Keep the legacy API behaviour for older clients.
            rows.append(dict(time=stamp,value=base))
        else:
            delta = closes[i]-(base+offset)
            steps = math.floor(abs(delta)/90)
            if steps:
                offset += (90*steps) if delta>0 else (-90*steps)
            rows.append(dict(time=stamp,value=base+offset,offset=offset))
        previous = angle
    return dict(rows=rows, corrected=harmonic!=0)
# ==================== END ASCENDANT TREND ====================

# ==================== START FUTURES PREMIUM SIGNAL ====================
def participation_signal(delta, previous_range, vix_change):
    bias = None
    if delta is not None and previous_range is not None:
        z1,z2,z3,z4 = [previous_range * .66 * x for x in (.12987,.3070,.5199,.751862)]
        bias = 'Highly Bullish' if delta < 0 else 'Bullish Reversal' if delta < z1 else 'Bullish' if delta < z2 else 'Neutral' if delta < z3 else 'Bearish Reversal' if delta < z4 else 'Highly Bearish'
    v = vix_change
    signal = None if v is None else 'Rangebound' if abs(v)<=1.5 else 'Mildly Bearish' if 1.5<v<=3 else 'Mildly Bullish' if -3<=v< -1.5 else 'Bearish' if v>3 else 'Bullish'
    return dict(signal=signal,bias=bias,vix_change=v)
# ==================== END FUTURES PREMIUM SIGNAL ====================

# OI VECTOR: identical strike basket for both observations.
def oi_vector_metrics(rows, strikes):
    import math
    if len(strikes)!=11 or any(k not in rows for k in strikes): return None
    ce=sum(rows[k][0] for k in strikes); pe=sum(rows[k][1] for k in strikes)
    if min(ce,pe)<=0: return None
    gc=sum(k*rows[k][0] for k in strikes)/ce
    gp=sum(k*rows[k][1] for k in strikes)/pe
    return dict(ce=gc,pe=gp,oib=100*(pe-ce)/(pe+ce),equilibrium=(gc+gp)/2,spread=gc-gp)

def oi_vector_point(current, previous, rows, old, strikes):
    m=oi_vector_metrics(rows,strikes)
    if m is None: return None
    prior=oi_vector_metrics(old,strikes)
    m.update(spot=current,bias='CE' if current>m['equilibrium'] else 'PE' if current<m['equilibrium'] else 'NEUTRAL',ce_delta=None,pe_delta=None,oib_delta=None)
    if prior is not None and previous is not None:
        for k in ('ce','pe','oib'): m[k+'_delta']=m[k]-prior[k]
    return m

# ==================== TRIGON ====================
def trigon_math(pairs, method="quadratic"):
    import math
    from statistics import median
    if len(pairs)!=5 or any(len(pair)!=2 or any(not math.isfinite(v) or v<=0 for v in pair) for pair in pairs):
        raise ValueError('Five complete positive premium pairs required')
    methods={"quadratic":lambda ce,pe:math.hypot(ce,pe)/math.sqrt(2), "projection":lambda ce,pe:(ce+pe)/2, "geometric":lambda ce,pe:math.sqrt(ce*pe)}
    if method not in methods: raise ValueError("Invalid TRIGON base method")
    base=median(methods[method](ce,pe) for ce,pe in pairs)
    return base, trigon_targets(base, 'arithmetic')

def trigon_targets(base, method='arithmetic'):
    import math
    if not math.isfinite(base) or base<=0:
        raise ValueError('Positive finite TRIGON base required')
    if method=='arithmetic':
        return {**{f'T{i}':base*(1+.135*i) for i in range(1,5)}, **{f'D{i}':base*(1-.135*i) for i in range(1,5)}}
    ratios={'geometric':math.sqrt(1.5), 'compact':1.5**.25}
    if method not in ratios: raise ValueError('Invalid TRIGON target method')
    q=ratios[method]
    return {**{f'T{i}':base*q**i for i in range(1,5)}, **{f'D{i}':base/q**i for i in range(1,5)}}

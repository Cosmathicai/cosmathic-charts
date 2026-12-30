"""Experimental, broker-independent latent phase discovery. No trading signals."""
import numpy as np

def infer_phase(spot, front, following, interval, now):
    from sklearn.mixture import GaussianMixture
    from sklearn.preprocessing import StandardScaler
    maps=[{b['time']:b for b in rows if b['time']+interval*60<=now} for rows in (spot,front,following)]
    times=sorted(set.intersection(*(set(m) for m in maps)))
    features=[]; stamps=[]
    for a,b in zip(times,times[1:]):
        if b-a!=interval*60: continue
        try:
            s,f,n=[m[b] for m in maps]; ps,pf,pn=[m[a] for m in maps]
            p=float(s['close']); q=float(ps['close']); fo=float(f['oi']); no=float(n['oi']); pfo=float(pf['oi']); pno=float(pn['oi'])
            if min(p,q,fo,no,pfo,pno)<=0: continue
            row=[np.log(p/q),(float(f['close'])-p)/p,(float(n['close'])-p)/p,np.log(fo/pfo),np.log(no/pno),no/(fo+no),abs(np.log(p/q)),np.log((fo+no)/(pfo+pno)),np.log(p/q)-np.log(float(ps['close'])/float(maps[0][a-interval*60]['close'])) if a-interval*60 in maps[0] else 0.0]
            if np.isfinite(row).all(): features.append(row); stamps.append(b)
        except (ValueError,TypeError,KeyError): continue
    unavailable=dict(status='Insufficient aligned data')
    if not stamps or stamps[-1]!=times[-1]: return unavailable
    x=np.asarray(features); d=x.shape[1]; split=len(x)*2//3
    if split<=d+1 or len(x)-split<=d: return unavailable
    scaler=StandardScaler().fit(x[:split]); z=scaler.transform(x)
    # Candidate complexity bounded by estimable parameter count, not trading thresholds.
    candidates=[]
    for k in range(1,1+min(7,split//(2*d+1))):
        model=GaussianMixture(k,covariance_type='diag',random_state=0).fit(z[:split]); candidates.append((model.bic(z[:split]),model))
    if not candidates: return unavailable
    model=min(candidates,key=lambda a:a[0])[1]
    if model.n_components<2 or not model.converged_: return dict(status='No distinct phases established')
    probs=model.predict_proba(z); k=model.n_components
    # Empirical one-step transitions; chronological validation against persistence.
    pairs=[i for i in range(1,split) if stamps[i]-stamps[i-1]==interval*60]
    counts=sum((np.outer(probs[i-1],probs[i]) for i in pairs),np.zeros((k,k)))
    if np.any(counts.sum(axis=1)==0): return unavailable
    trans=counts/counts.sum(axis=1,keepdims=True)
    tests=[i for i in range(split,len(z)) if stamps[i]-stamps[i-1]==interval*60]
    if not tests: return unavailable
    loss=np.mean([np.sum((probs[i-1]@trans-probs[i])**2) for i in tests]); baseline=np.mean([np.sum((probs[i-1]-probs[i])**2) for i in tests])
    current=int(np.argmax(probs[-1])); future=probs[-1]@trans; alternative=int(np.argmax(np.where(np.arange(k)==current,-1,future)))
    # Interpret learned centroids relative to the training distribution.
    # These are semantic proxies, not verified institutional intentions.
    centers=model.means_; raw=scaler.inverse_transform(centers)
    names=[]
    for c,r in zip(centers,raw):
        direction=r[0]; activity=c[7]; displacement=c[6]; acceleration=r[8]
        scores={
            'ABSORPTION': activity-displacement,
            'ACCUMULATION': c[0]+activity-displacement if direction>0 else -np.inf,
            'DISTRIBUTION': -c[0]+activity-displacement if direction<0 else -np.inf,
            'BULLISH EXPANSION': displacement+c[0] if direction>0 and acceleration>0 else -np.inf,
            'BEARISH EXPANSION': displacement-c[0] if direction<0 and acceleration<0 else -np.inf,
            'EXHAUSTION': displacement-activity if direction*acceleration<0 else -np.inf,
            'EQUILIBRIUM': -abs(c[0])-abs(activity)-displacement,
        }
        names.append(max(scores,key=scores.get))
    labels=sorted(set(names)); membership=np.array([[name==label for label in labels] for name in names],dtype=float)
    present=probs[-1]@membership; forecast=future@membership
    current=int(np.argmax(present)); alternative=int(np.argmax(np.where(np.arange(len(labels))==current,-1,forecast)))
    # Learn relative rollover intensity from positive next-share changes.
    migration=np.diff(x[:,5]); training=migration[:split-1]; rollover=None
    positive=training[training>0]
    if len(positive)>=3 and len(migration):
        if migration[-1]<=0: rollover='LOW'
        else:
            lo,hi=np.quantile(positive,[1/3,2/3]); rollover='LOW' if migration[-1]<=lo else 'MODERATE' if migration[-1]<=hi else 'HIGH'
    valid=loss<baseline and len(labels)>1
    return dict(status='Experimental centroid interpretation; transition validated against persistence',phase=labels[current],probability=float(present[current]),transition=float(1-forecast[current]) if valid else None,emerging=labels[alternative] if valid else None,horizon=interval,rollover=rollover,validation_skill=float(1-loss/baseline) if valid and baseline>0 else None,validation_samples=len(tests))


def select_phase(candidates):
    # Relative out-of-sample improvement over persistence, not raw confidence.
    valid=[r for r in candidates if r.get('validation_skill') is not None and r.get('transition') is not None]
    if not valid:
        return dict(status='No timeframe passed transition validation')
    best=max(valid,key=lambda r:(r['validation_skill'],r['validation_samples']))
    return {k:v for k,v in best.items() if k not in ('rollover','validation_skill','validation_samples')}

"""Broker transport and read-only normalized data interface. No credential storage."""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
import requests
import logging
log = logging.getLogger("uvicorn.error")

IST = timezone(timedelta(hours=5, minutes=30))
BROKERS = {'Dhan': {'base': 'https://api.dhan.co/v2'}, 'Upstox': {'base': 'https://api.upstox.com'}}

def broker_request(broker, method, path, transport=None, **kwargs):
    if not path.startswith('/') or path.startswith('//'):
        raise ValueError('Expected relative API path')
    kwargs.setdefault('allow_redirects', False)
    return (transport or (lambda m,u,**kw: requests.request(m,u,**kw)))(method, BROKERS[broker]['base'] + path, **kwargs)

class UpstoxData:
    def __init__(self, token, transport=None):
        self._token = token
        self._transport = transport
    def _get(self, path, params=None):
        r = broker_request('Upstox','get',path,self._transport,headers={'Authorization':'Bearer '+self._token,'Accept':'application/json'},params=params,timeout=30)
        log.info('Market data source=UPSTOX operation=%s HTTP=%s', path.split('/')[2], r.status_code)
        r.raise_for_status()
        j=r.json()
        if j.get('status')!='success' or 'data' not in j: raise ValueError('Upstox data unavailable')
        return j['data']
    def quotes(self, keys):
        return self._get('/v3/market-quote/quotes',{'instrument_key':','.join(keys)})
    def contracts(self, key):
        return self._get('/v2/option/contract',{'instrument_key':key})
    def chain(self,key,expiry):
        return self._get('/v2/option/chain',{'instrument_key':key,'expiry_date':expiry})
    def candles(self,key,unit,interval,start=None,end=None,regular_session=False):
        k=quote(key,safe='')
        if (start is None)!=(end is None): raise ValueError('Both dates required')
        path=(f'/v3/historical-candle/intraday/{k}/{unit}/{interval}' if start is None else f'/v3/historical-candle/{k}/{unit}/{interval}/{end}/{start}')
        rows={}
        for raw in self._get(path)['candles']:
            t=datetime.fromisoformat(raw[0])
            stamp=int(t.timestamp())
            rows[stamp]=dict(time=stamp,open=float(raw[1]),high=float(raw[2]),low=float(raw[3]),close=float(raw[4]),volume=raw[5],oi=raw[6])
        return [rows[k] for k in sorted(rows)]

# Compatibility boundary: numeric internal IDs are derived from broker keys,
# never sent to Upstox. Existing indicator and chart schemas are preserved.
import hashlib, gzip, threading

def internal_id(key):
    return str(int.from_bytes(hashlib.sha256(key.encode()).digest()[:6], 'big'))

class UpstoxBridge(UpstoxData):
    def __init__(self, token):
        super().__init__(token)
        self.keys={}
        self.frame=None
        self.lock=threading.RLock()
    def master(self):
        import pandas as pd
        with self.lock:
            if self.frame is not None: return self.frame
            r=requests.get('https://assets.upstox.com/market-quote/instruments/exchange/complete.json.gz',timeout=90)
            r.raise_for_status()
            import json
            data=json.loads(gzip.decompress(r.content) if r.content[:2]==b'\x1f\x8b' else r.content)
            rows=[]
            for x in data:
                key=x.get('instrument_key'); seg=x.get('segment',''); typ=x.get('instrument_type',''); ex=x.get('exchange',seg.split('_')[0]); root=x.get('underlying_key')
                if not key: continue
                s={'NSE_INDEX':'I','BSE_INDEX':'I','NSE_EQ':'E','BSE_EQ':'E','NSE_FO':'D','BSE_FO':'D','MCX_FO':'M','NSE_CD':'C','BSE_CD':'C'}.get(seg)
                if not s: continue
                kind='INDEX' if s=='I' else 'EQUITY' if s=='E' else ('OPT' if typ in ('CE','PE') else 'FUT')+('COM' if s=='M' else 'CUR' if s=='C' else 'IDX' if x.get('underlying_type')=='INDEX' else 'STK')
                sid=internal_id(key)
                if sid in self.keys and self.keys[sid]!=key: raise ValueError('Instrument ID collision')
                self.keys[sid]=key
                exp=x.get('expiry'); expiry=datetime.fromtimestamp(exp/1000,IST).date().isoformat() if isinstance(exp,(int,float)) else str(exp or '')[:10]
                name=x.get('trading_symbol') or x.get('name') or key
                rows.append(dict(SECURITY_ID=sid,EXCH_ID=ex,SEGMENT=s,INSTRUMENT=kind,SYMBOL_NAME=name,DISPLAY_NAME=name,UNDERLYING_SYMBOL=x.get('underlying_symbol') or '',UNDERLYING_SECURITY_ID=internal_id(root) if root else '',SM_EXPIRY_DATE=expiry,STRIKE_PRICE=str(x.get('strike_price','')),OPTION_TYPE=typ if typ in ('CE','PE') else '',TICK_SIZE=str(x.get('tick_size',''))))
            self.frame=pd.DataFrame(rows).fillna('')
            return self.frame
    def key(self,sid):
        self.master(); return self.keys[str(sid)]
    def quote_payload(self, instruments):
        result={}; reverse={self.key(sid):(seg,str(sid)) for seg,ids in instruments.items() for sid in ids}
        keys=list(reverse)
        for i in range(0,len(keys),100):
            for row in self.quotes(keys[i:i+100]).values():
                key=row.get('instrument_token') or row.get('instrument_key')
                if key not in reverse: continue
                seg,sid=reverse[key]; result.setdefault(seg,{})[sid]=dict(row,last_price=row.get('last_price',row.get('ltp')),oi=row.get('oi'),ohlc=row.get('ohlc') or {})
        return result
    def chain_payload(self,sid,expiry):
        rows=self.chain(self.key(sid),expiry); out={'oc':{},'last_price':None}
        for row in rows:
            out['last_price']=row.get('underlying_spot_price'); legs={}
            for side,field in [('ce','call_options'),('pe','put_options')]:
                opt=row.get(field) or {}; md=opt.get('market_data') or {}; gr=opt.get('option_greeks') or {}; key=opt.get('instrument_key')
                if key: legs[side]=dict(md,security_id=internal_id(key),last_price=md.get('ltp'),previous_oi=md.get('prev_oi'),implied_volatility=gr.get('iv'),greeks=gr)
            out['oc'][str(row['strike_price'])]=legs
        return out
    def history_payload(self,p,daily=False):
        key=self.key(p['securityId']); start=datetime.fromisoformat(p['fromDate']).date(); end=datetime.fromisoformat(p['toDate']).date(); today=datetime.now(IST).date(); rows=[]
        unit='days' if daily else 'minutes'; interval=1 if daily else int(p['interval']); end=min(end-timedelta(days=1) if daily else end,today)
        # Upstox daily history begins in 2000; API date windows are chunked.
        if daily: start=max(start,datetime(2000,1,1).date())
        while start<=min(end,today-timedelta(days=1)):
            stop=min(end,today-timedelta(days=1),start+timedelta(days=364 if daily else 29))
            rows.extend(self.candles(key,unit,interval,str(start),str(stop))); start=stop+timedelta(days=1)
        if not daily and start<=today<=end: rows.extend(self.candles(key,unit,interval))
        return {k:[r[src] for r in rows] for k,src in [('timestamp','time'),('open','open'),('high','high'),('low','low'),('close','close'),('volume','volume'),('open_interest','oi')]}
    def request(self,method,path,**kwargs):
        p=kwargs.get('json') or {}
        if path=='/profile': data={'dhanClientId':kwargs['headers']['client-id']}; self.master(); self.quotes([next(k for k in self.keys.values() if k.startswith('NSE_INDEX|'))]); return CompatResponse(data)
        if path.startswith('/marketfeed/'): return CompatResponse({'status':'success','data':self.quote_payload(p)})
        if path=='/charts/intraday' or path=='/charts/historical': return CompatResponse(self.history_payload(p,path.endswith('historical')))
        if path=='/optionchain': return CompatResponse({'status':'success','data':self.chain_payload(p['UnderlyingScrip'],p['Expiry'])})
        if path=='/optionchain/expirylist': return CompatResponse({'status':'success','data':sorted({r['expiry'] for r in self.contracts(self.key(p['UnderlyingScrip']))})})
        raise ValueError('Unsupported read-only Upstox operation')

class CompatResponse:
    ok=True; status_code=200; text=''
    def __init__(self,data): self.data=data
    def json(self): return self.data
    def raise_for_status(self): pass

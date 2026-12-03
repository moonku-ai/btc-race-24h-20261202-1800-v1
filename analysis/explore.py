import gzip, json, statistics
K='/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-kit/btc-race-24h-20261202-1800-kit'
bars=[]
with gzip.open(K+'/dataset/bars/CBBTC.ndjson.gz','rt') as f:
    for line in f:
        b=json.loads(line)
        bars.append({k:(int(v) if isinstance(v,str) and v.lstrip('-').isdigit() else v) for k,v in b.items() if k in ('t','o','h','l','c')})
        bars[-1]['od']=int(json.loads(line)['o_depth'][0]); bars[-1]['cd']=int(json.loads(line)['c_depth'][0])
print('n',len(bars),'t0',bars[0]['t'],'t_last',bars[-1]['t'])
o0=bars[0]['o']; cl=bars[-1]['c']
print('open %.2f close %.2f ret %.2f%%'%(o0/1e5, cl/1e5, (cl-o0)/o0*100))
print('min close %.2f max close %.2f'%(min(b['c'] for b in bars)/1e5, max(b['c'] for b in bars)/1e5))
print('flat bars', sum(1 for b in bars if b['o']==b['c']==b['h']==b['l']))
rets=[(bars[i]['c']-bars[i-1]['c'])/bars[i-1]['c'] for i in range(1,len(bars))]
print('1m ret mean %.1f bps stdev %.1f bps'%(statistics.mean(rets)*1e4, statistics.pstdev(rets)*1e4))
print('abs 1m ret mean %.1f bps; |ret|>13bps: %d bars; |ret|>26bps: %d'%(statistics.mean(abs(r) for r in rets)*1e4, sum(1 for r in rets if abs(r)>0.0013), sum(1 for r in rets if abs(r)>0.0026)))
# hourly closes
for h in range(0,24,4):
    seg=bars[h*60:(h+4)*60]
    print('H%02d-%02d open %.0f close %.0f ret %.2f%%'%(h,h+4,seg[0]['o']/1e5,seg[-1]['c']/1e5,(seg[-1]['c']-seg[0]['o'])/seg[0]['o']*100))
print('depth o: min %.0f max %.0f mean %.0f (USDC)'%(min(b['od'] for b in bars)/1e6, max(b['od'] for b in bars)/1e6, statistics.mean(b['od'] for b in bars)/1e6))
# up/down runs: how many 1m moves reverse next bar (mean reversion?)
rev=sum(1 for i in range(2,len(bars)) if (bars[i]['c']-bars[i-1]['c'])*(bars[i-1]['c']-bars[i-2]['c'])<0)
print('reversal rate %.2f'%(rev/(len(bars)-2)))
# max drawdown of price from running high (in bps)
peak=bars[0]['c']; mdd=0
for b in bars:
    peak=max(peak,b['c']); mdd=max(mdd,(peak-b['c'])/peak)
print('price max DD %.2f%%'%(mdd*100))
json.dump(bars, open('/home/hatch/workspace/makefun/btc-race-24h-20261202-1800-v1/analysis/bars.json','w'))
print('saved bars.json')

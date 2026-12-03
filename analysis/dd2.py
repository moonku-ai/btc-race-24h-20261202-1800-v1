import sys, itertools
sys.path.insert(0,'.')
exec(open('dd_check.py').read().split("base = ")[0])
base = dict(w=60, dip1=80, leg=30, tp=50, arm=30, trail=30, stop=100000,
            maxhold=720, maxlots=20, cooldown=1, regime_cut=150,
            range_boost=1, loss_limit=100, lock=None, slice_qty=125000)
for tp,arm,trail in itertools.product([45,50,55,60,70],[20,30,40],[20,30,40,50]):
    p=dict(base,tp=tp,arm=arm,trail=trail)
    ra=run_dd(BARS_A,p); rb=run_dd(BARS_B,p)
    print('tp=%d arm=%d trail=%d | A $%6.2f dd %.4f | B $%6.2f dd %.4f | tot $%6.2f min $%6.2f tr %d' % (
        tp,arm,trail, ra['net'],ra['max_dd'], rb['net'],rb['max_dd'], ra['net']+rb['net'], min(ra['net'],rb['net']), ra['trades']+rb['trades']))

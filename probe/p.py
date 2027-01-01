import sys,re,os
sys.path.insert(0,'scripts')
import update as u
for pc,url in u.FPE.items():
    try:
        p=u.get(url); t=u.text(p)
        for m in list(re.finditer(r"Unleaded Petrol \(E10\)",t,re.I))[:3]: print(pc,'CTX',repr(t[max(0,m.start()-30):m.end()+110]))
        print(pc,'DATES',re.findall(r'"dateModified"\s*:\s*"([^"]+)"',p)[:2], [t[m.start():m.start()+60] for m in re.finditer(r"last changed|Updated",t)][:3])
    except Exception as e: print(pc,'ERR',e)
try:
    t=u.text(u.get(u.UK_URL))
    for m in list(re.finditer(r"Live avg|Live average|Current average price",t))[:5]: print('UK',repr(t[max(0,m.start()-60):m.end()+150]))
except Exception as e: print('UK ERR',e)
for n,url in {
 'eia_api':'https://api.eia.gov/v2/petroleum/pri/spt/data/?api_key=DEMO_KEY&frequency=daily&data[0]=value&facets[series][]=RBRTE&sort[0][column]=period&sort[0][direction]=desc&length=40',
 'eia_xls':'https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls',
 'eia_today':'https://www.eia.gov/todayinenergy/prices.php',
 'datasets':'https://raw.githubusercontent.com/datasets/oil-prices/main/data/brent-daily.csv',
 'stooq':'https://stooq.com/q/d/l/?s=cb.f&i=d',
 'yahoo2':'https://query2.finance.yahoo.com/v8/finance/chart/BZ%3DF?range=3mo&interval=1d',
 'fred':u.FRED.format('DCOILBRENTEU','2026-10-01'),
 'ecb':u.ECB_URL,'frankfurter':'https://api.frankfurter.dev/v1/2026-11-15..?base=GBP&symbols=USD'}.items():
    try:
        p=u.get(url); print(n,'OK',len(p),repr(p[:250]),'...',repr(p[-160:]))
    except Exception as e: print(n,'ERR',e)

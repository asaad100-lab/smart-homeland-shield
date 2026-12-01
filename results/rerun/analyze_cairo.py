import json,sys,numpy as np
rng=np.random.default_rng(7)
for f,d in ((a,int(a.split("_d")[1][0])) for a in sys.argv[1:]):
    rs=[json.loads(l) for l in open("results/rerun/"+f)]
    print("=== density %d vehicles/km road (30%% equipped)"%d)
    for R in (2,5,10,20):
        S={a:{r['job']['seed']:r for r in rs if r['job']['R_km']==R and r['job']['arm']==a} for a in ('P','source_only','epidemic','snw8')}
        any_=S['P'][1]
        out="R=%2d veh %5d eq %4d beacons %3d |"%(R,any_['n_veh'],any_['n_eq'],any_['n_beacons'])
        for a in S:
            v=np.array([np.mean(r['center_delivered']) for r in S[a].values()])*100
            out+=" %s %.1f"%(a,v.mean())
        print(out)
        for a in ('source_only','epidemic','snw8'):
            dd=np.array([np.mean(S['P'][k]['center_delivered'])-np.mean(S[a][k]['center_delivered']) for k in S['P']])*100
            m=dd[rng.integers(0,len(dd),(10000,len(dd)))].mean(1)
            print("     P-%-11s %+6.1f [%+6.1f,%+6.1f]"%(a,dd.mean(),*np.percentile(m,[2.5,97.5])),end="")
        txP=np.mean([r['tx_data'] for r in S['P'].values()]);txE=np.mean([r['tx_data'] for r in S['epidemic'].values()])
        dl=[t for r in S['P'].values() for t in r['center_delay'] if t==t]
        print("\n     tx P/Epi %.2f  P delay med %s"%(txP/txE,"%.1f"%np.median(dl) if dl else "-"))

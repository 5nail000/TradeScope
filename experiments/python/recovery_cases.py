"""Dialog 011 controls. All outcomes synthetic."""
from dataclasses import replace
import json

from recovery_lab import Case, alternative, cluster_interval, cohort, incidence

TAG="LAB/A/v1/SET1/X/BUY/regular"
START=((0,0,0),(100,-3000,300))


def fixtures():
    return [
        Case("1","alpha",TAG,START+((110,0,0),(140,-2000,200))),
        Case("2","alpha",TAG,START+((120,-5000,500),)),
        Case("3","beta",TAG,START+((120,-1100,110),(125,None,None),(150,1000,0))),
        Case("4","gamma",TAG,START+((130,1000,0),)),
        Case("5","delta",TAG,START+((140,-4000,400),),closed=False),
        Case("6","zeta",TAG,((0,-100,10),)),
        Case("7","mu","other",START),
        Case("8","theta",TAG,START,complete_start=False),
    ]


def controls():
    out = {}
    for goal in ("recovery","profit","deeper"):
        group,excluded,reasons=cohort(fixtures(),TAG,300,500,goal)
        out[goal] = dict(summary=incidence(group,40),excluded=excluded,reasons=reasons,
                         bootstrap=cluster_interval(group,40))
    # Whole two-leg baskets share the same outcome, creating within-basket dependence.
    sample = [replace(fixtures()[(i//2)%2],uid=str(i),cluster=str(i//2)) for i in range(24)]
    out["interval_check"]=cluster_interval(cohort(sample,TAG,300,500,"recovery")[0],40)
    path=[(1,-2),(5000,300),(7250,-10),(7250,-50),(10000,120),(10001,120)]
    out["alternative"]={label:alternative(path,**kw) for label,kw in
                        [("sl",dict(sl=40)),("tp",dict(tp=200)),("be",dict(arm=100)),
                         ("trailing",dict(trail=80)),("held",{})]}
    return out


if __name__=="__main__":
    print(json.dumps(controls(),default=str,indent=2))

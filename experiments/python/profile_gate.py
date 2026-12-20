"""VPS-03. Read-only synthetic manifest comparison. No MT5, files or network calls."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Chart:
    key: str
    symbol: str
    timeframe: str
    expert: str
    version: str
    config: str
    mode: str
    indicators: tuple = ()
    needs_dll: bool = False


@dataclass(frozen=True)
class Profile:
    account: str  # synthetic environment alias
    server: str
    charts: tuple
    urls: tuple
    request_enabled: bool
    algo_enabled: bool
    demo: bool


@dataclass(frozen=True)
class Evidence:
    stage: str
    run: str
    sequence: int
    local: Profile
    remote: Profile | None
    limit: int | None
    sources: tuple | None   # independent active copies of the test stream
    access_revoked: bool | None


def inspect(baseline, observer, endpoint, evidence):
    """Fixed demo drill only. Approval of an action is never an output."""
    if (baseline.demo is not True or baseline.algo_enabled is not False or
            not baseline.account or not baseline.server or not baseline.charts
            or len({c.key for c in baseline.charts}) != len(baseline.charts)
            or observer.key in {c.key for c in baseline.charts}
            or observer.mode!="observe" or not endpoint or endpoint in baseline.urls
            or len(set(baseline.urls)) != len(baseline.urls)
            or any(c.mode!="fixture" for c in baseline.charts)
            or any(c.needs_dll or not all((c.key,c.symbol,c.timeframe,c.expert,c.version,c.config))
                   for c in (*baseline.charts,observer))):
        raise ValueError("Invalid demo reference")
    issues, missing = set(),set()
    stages = ("before","staged","installed","revoked","restaged","restored")
    evidence = tuple(evidence)
    if not evidence:
        return dict(status="incomplete",issues=[],missing=["before"])
    if (tuple(e.stage for e in evidence)!=stages[:len(evidence)]
            or not evidence[0].run or len({e.run for e in evidence})!=1
            or any(y.sequence<=x.sequence for x,y in zip(evidence,evidence[1:]))):
        raise ValueError("Inconsistent evidence sequence")
    for e in evidence:
        local_a = e.stage in ("staged","installed","revoked")
        remote_a = e.stage in ("installed","revoked","restaged")
        if type(e.limit) is not int or e.limit<=0:
            missing.add(e.stage+":limit")
        elif len(baseline.charts)+int(e.stage!="restored")>e.limit:
            issues.add(e.stage+":capacity")
        if e.sources is None:
            missing.add(e.stage+":sources")
        elif e.sources!=("remote",):
            issues.add(e.stage+":sources")
        if e.stage in ("revoked","restaged","restored"):
            if e.access_revoked is None:
                missing.add(e.stage+":access")
            elif e.access_revoked is not True:
                issues.add(e.stage+":access")
        for location,actual,with_a in (("local",e.local,local_a),("remote",e.remote,remote_a)):
            prefix = e.stage+":"+location+":"
            if actual is None:
                missing.add(prefix+"manifest")
                continue
            if (actual.demo is not True or (actual.account,actual.server)!=(baseline.account,baseline.server)):
                issues.add(prefix+"scope")
            if actual.algo_enabled is not (location=="remote"):
                issues.add(prefix+"algo")
            expected = baseline.charts+((observer,) if with_a else ())
            if actual.charts!=expected:
                issues.add(prefix+"charts")
            urls = baseline.urls+((endpoint,) if with_a else ())
            if (sorted(actual.urls)!=sorted(urls)
                    or actual.request_enabled is not (with_a or baseline.request_enabled)):
                issues.add(prefix+"webrequest")
    missing.update(stages[len(evidence):])
    return dict(status="blocked" if issues else "incomplete" if missing else "verified_fixture",
                issues=sorted(issues),missing=sorted(missing))

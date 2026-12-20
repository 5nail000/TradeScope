"""Synthetic QUEUE-01 sensitivity analysis. No assumption about actual MT5 eviction order."""
from collections import Counter, deque
from dataclasses import dataclass

# One illustrative cycle. A sees 11 messages, B sees six, H has four durable objects.
CYCLE=("request_open","order_open","deal_open","request_sl1","sl1","request_sl2","sl2",
       "request_rejected","request_close","order_close","deal_close")


@dataclass(frozen=True)
class Fact:
    cycle: int
    kind: str
    arrival_us: int

    @property
    def in_history(self):
        return self.kind.startswith(("order_","deal_"))


def source(cycles=100):
    return [Fact(i,k,1000*(i*len(CYCLE)+j)) for i in range(cycles) for j,k in enumerate(CYCLE)]


def loss_counts(items):
    return dict(sorted(Counter(r.kind for r in items).items()))


def replay(*,role="A",split=False,capacity=1024,buffer=2048,hold_us=1800000,
           service_us=100,send_us=200,evict="oldest",external=True):
    """Two finite FIFOs. Source id is available only to the independent checker."""
    if (role not in ("A","B") or evict not in ("oldest","newest") or
            min(capacity,buffer,service_us,send_us)<1 or hold_us<0):
        raise ValueError("Invalid scenario")
    all_events=source()
    offered=[r for r in all_events if role=="A" or not r.kind.startswith("request_")]
    incoming=deque()
    outbox=deque()
    delivered=[]
    before=[]
    after=[]
    next_handler=0 if split else hold_us
    next_sender=hold_us
    peak_in=peak_out=0
    local_seq=0
    waits=[]
    tail=[]

    def send_until(limit):
        nonlocal next_sender
        while outbox and max(next_sender,outbox[0][1])<=limit:
            r,queued=outbox.popleft()
            next_sender=max(next_sender,queued)+send_us
            delivered.append(r)
            tail.append(next_sender-queued)

    def serve_until(limit):
        nonlocal next_handler,local_seq,peak_out
        while incoming and max(next_handler,incoming[0].arrival_us)<=limit:
            r=incoming.popleft()
            entered=max(next_handler,r.arrival_us)
            waits.append(entered-r.arrival_us)
            local_seq+=1
            next_handler=entered+service_us
            send_until(next_handler)
            if len(outbox)==buffer:
                after.append(r)
            else:
                outbox.append((r,next_handler))
                peak_out=max(peak_out,len(outbox))

    for r in offered:
        serve_until(r.arrival_us)
        if len(incoming)==capacity:
            if evict=="newest":
                before.append(r)
                continue
            before.append(incoming.popleft())
        incoming.append(r)
        peak_in=max(peak_in,len(incoming))
    serve_until(float("inf"))
    send_until(float("inf"))
    if Counter(delivered+after+before)!=Counter(offered):
        raise AssertionError("Unaccounted event")
    # H restores identities, not receipt times, notifications or intermediate states.
    history={(r.cycle,r.kind) for r in all_events if r.in_history}
    observed={(r.cycle,r.kind) for r in delivered if r.in_history}
    restored=history-observed
    unresolved=[r for r in before+after if not r.in_history]
    return dict(role=role,split=split,evict=evict,attempts=500,rejections=100,
                offered=len(offered) if external else None,entered=local_seq,
                delivered=len(delivered),peak_in=peak_in,peak_out=peak_out,
                pre_entry=loss_counts(before) if external else None,post_entry=loss_counts(after),
                missing=len(before)+len(after) if external else None,
                local_seq_gaps=0,coverage=("unknown" if not external else
                    "partial" if before or after else "complete"),
                max_wait_us=max(waits) if external else None,service_us=service_us,
                max_outbox_us=max(tail),drain_after_input_us=max(0,next_sender-offered[-1].arrival_us),
                restored_operations=len(restored),history_operations=len(observed|history),
                unresolved=loss_counts(unresolved) if external else None)


if __name__=="__main__":
    import json
    print(json.dumps([replay(),replay(evict="newest"),replay(split=True),
                      replay(split=True,buffer=1024),replay(role="B"),replay(external=False)],indent=2))

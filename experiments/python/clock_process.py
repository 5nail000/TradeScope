"""LAT-06. Two disposable observers, parent reference clock, local pipes only."""
from dataclasses import dataclass
from multiprocessing import get_context
from multiprocessing.connection import wait
from time import monotonic, perf_counter_ns, sleep

from clock_pair import Endpoint, Event, Exchange, Observation, compare
from stage_report import check

ROLES = ("A", "B")
TIMEOUT = 30


def stamp():
    return perf_counter_ns()//1000


def receive(pipe, deadline):
    check(pipe.poll(max(0, deadline-monotonic())), "Observer timeout")
    return pipe.recv()


def worker(pipe, role, session):
    # Constant local origins. Only the shifted readings leave this process before scoring.
    shift = 600000 if role == "A" else 1000000
    with pipe:
        while True:
            command = receive(pipe, monotonic()+TIMEOUT)
            if command == "stop":
                return
            phase, block = command
            check(phase in ("begin", "resume"), "Unknown phase")
            endpoint = Endpoint(role, "child-"+role, session, "one", "parent", block)

            def exchange(start):
                rows = []
                for i in range(start, start+5):
                    key = f"{block}-{role}-{i}"
                    sent = stamp()+shift
                    pipe.send(("probe", key))
                    echo, server = receive(pipe, monotonic()+TIMEOUT)
                    received = stamp()+shift
                    check(echo == key, "Wrong probe reply")
                    rows.append(Exchange(endpoint, key, sent, server, received))
                return tuple(rows)

            if phase == "begin":
                pipe.send(("before", exchange(0)))
            else:
                pipe.send(("resumed", endpoint))
            instruction = receive(pipe, monotonic()+TIMEOUT)
            if instruction == "stop":
                return
            event, pause_us = instruction
            receipt = stamp()
            if pause_us:
                sleep(pause_us/1000000)
            entry = stamp()
            pipe.send("entered")
            check(receive(pipe, monotonic()+TIMEOUT) == "after", "Bad release")
            rows = exchange(5)
            pipe.send(("after", Observation(endpoint, event, entry+shift, rows, 2, 0)))
            check(receive(pipe, monotonic()+TIMEOUT) == "reveal", "Missing frozen verdict")
            pipe.send((receipt, entry, shift))


class Child:
    def __init__(self, role, generation):
        ctx = get_context("spawn")
        self.pipe, local = ctx.Pipe()
        self.process = ctx.Process(target=worker, args=(local, role, f"{role}-{generation}"))
        try:
            self.process.start()
        except BaseException:
            self.pipe.close()
            raise
        finally:
            local.close()

    def close(self, graceful):
        try:
            if graceful:
                self.pipe.send("stop")
                self.process.join(TIMEOUT)
                check(self.process.exitcode == 0, "Worker did not exit cleanly")
        finally:
            self.pipe.close()
            if self.process.is_alive():
                self.process.terminate()
            self.process.join()
            self.process.close()


def phase(children, name, block):
    """Timestamp an exchange in the parent between request reception and response."""
    pending = {c.pipe: role for role, c in children.items()}
    counters = dict.fromkeys(ROLES, 0)
    responses = {}
    deadline = monotonic()+TIMEOUT
    while pending:
        available = wait(list(pending), max(0, deadline-monotonic()))
        check(available, "Probe timeout")
        for pipe in available:
            role = pending[pipe]
            kind, payload = pipe.recv()
            if kind == "probe":
                i = counters[role] + (0 if name == "before" else 5)
                check(payload == f"{block}-{role}-{i}" and counters[role] < 5, "Out-of-order probe")
                pipe.send((payload, stamp()))
                counters[role] += 1
            else:
                check(kind == name and counters[role] == 5, "Incomplete calibration phase")
                responses[role] = payload
                del pending[pipe]
    return responses


@dataclass(frozen=True)
class Decision:
    order: str
    interval: tuple | None
    a: tuple | None
    b: tuple | None
    reason: str | None


def freeze(a, b):
    result = compare(a, b)
    return Decision(result["order"], result["interval_us"], result.get("a_us"),
                    result.get("b_us"), result["reason"])


def score(decision, controls, observations, *, fault=None):
    """Use withheld unshifted timestamps only after the decision has been frozen."""
    for role, obs in observations.items():
        received, entry, offset = controls[role]
        check(received <= entry and entry+offset == obs.entry, "Wrong event witness")
        check(all(p.sent-offset <= p.server <= p.received-offset for p in obs.probes),
              "Reference reading outside exchange")
    a, b = (controls[r][1] for r in ROLES)
    exact = b-a
    if fault:
        reason = {"missing": "wrong_probe_count", "restart": "foreign_probe"}[fault]
        check(decision.order == "unavailable" and decision.interval is None and
              decision.reason == reason, "Fault accepted or wrong exclusion")
        return dict(order=decision.order, reason=reason)
    check(decision.interval is not None, "Unexpected loss of order interval")
    lo, hi = decision.interval
    check(decision.a[0] <= a <= decision.a[1] and decision.b[0] <= b <= decision.b[1] and
          lo <= exact <= hi, "Missed clock witness")
    check(decision.order == "ambiguous" or (decision.order == "A_first" and exact > 0) or
          (decision.order == "B_first" and exact < 0), "False direction")
    return dict(order=decision.order, exact_us=exact, width_us=hi-lo,
                receipt_delta_us=controls["B"][0]-controls["A"][0],
                wait_a_us=a-controls["A"][0], wait_b_us=b-controls["B"][0])


def run(plans):
    """Each plan is (case, send-first role, pause for A, pause for B, fault)."""
    children = {}
    generation = 1
    results = []
    try:
        for role in ROLES:
            children[role] = Child(role, generation)
        for index, (case, first, pause_a, pause_b, fault) in enumerate(plans):
            check(first in ROLES and fault in (None, "missing", "restart") and
                  all(type(x) is int and 0 <= x <= 1000000 for x in (pause_a, pause_b)) and
                  not (pause_a and pause_b), "Bad plan")
            block = str(index+1)
            event = Event("synthetic", "S", "deal-"+block, "deal_added", "v1")
            for child in children.values():
                child.pipe.send(("begin", block))
            before = phase(children, "before", block)
            if fault == "restart":
                # The old observer has completed only its pre-event phase.
                old = children.pop("B")
                old.close(True)
                generation += 1
                new = children["B"] = Child("B", generation)
                new.pipe.send(("resume", block))
                status, endpoint = receive(new.pipe, monotonic()+TIMEOUT)
                check(status == "resumed" and endpoint.session != before["B"][0].endpoint.session,
                      "Session did not change")
            order = ROLES if first == "A" else ROLES[::-1]
            for role in order:
                children[role].pipe.send((event, pause_a if role == "A" else pause_b))
            for child in children.values():
                check(receive(child.pipe, monotonic()+TIMEOUT) == "entered", "Handler not reached")
            for child in children.values():
                child.pipe.send("after")
            after = phase(children, "after", block)
            combined = {}
            for role, obs in after.items():
                probes = before[role]+obs.probes
                if role == "B" and fault == "missing":
                    probes = probes[1:]
                combined[role] = Observation(obs.endpoint, obs.event, obs.entry, probes,
                                             obs.error_us, obs.drift_ppm)
            decision = freeze(combined["A"], combined["B"])
            for child in children.values():
                child.pipe.send("reveal")
            controls = {r: receive(c.pipe, monotonic()+TIMEOUT) for r, c in children.items()}
            row = score(decision, controls, combined, fault=fault)
            results.append(dict(row, case=case, sent_first=first))
        for role in ROLES:
            children.pop(role).close(True)
        return results
    finally:
        for child in children.values():
            child.close(False)

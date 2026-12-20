"""TICKS-11. Independent in-memory evidence for disposable offline journals."""
from dataclasses import dataclass

from tick_recovery import header
from tick_version_metrics import evaluate_versions
from tick_versions import sealed_view


@dataclass(frozen=True)
class Anchor:
    binding: str
    count: int
    seal: bytes


class AnchorError(ValueError):
    """The exception name is recorded per instrument by evaluate_versions."""


class MissingAnchor(AnchorError):
    pass


class InvalidAnchor(AnchorError):
    pass


class JournalBehind(AnchorError):
    pass


class DifferentBranch(AnchorError):
    pass


class UnconfirmedTail(AnchorError):
    pass


class IncompletePlan(AnchorError):
    pass


def _match(src, seals, anchor):
    if anchor is None:
        raise MissingAnchor()
    if (not isinstance(anchor, Anchor) or anchor.binding != header(src)
            or type(anchor.count) is not int or anchor.count < 1
            or type(anchor.seal) is not bytes or len(anchor.seal) != 32):
        raise InvalidAnchor()
    if anchor.count > len(seals):
        raise JournalBehind()
    if anchor.seal != seals[anchor.count-1]:
        raise DifferentBranch()


def _checked(journal):
    state, verdict, seals = sealed_view(*journal)
    if verdict["status"] == "missing_plan":
        raise IncompletePlan()
    return state, verdict, seals


def initial_anchor(journal):
    """Only for trusted enrollment of a fresh fixture. Never used during recovery."""
    _, _, seals = _checked(journal)
    if len(seals) != 1:
        raise InvalidAnchor("Expected the first observed snapshot")
    return Anchor(header(journal[2]), 1, seals[0])


def advance_anchor(journal, previous):
    """Explicit acknowledgment, allowed only on the already confirmed branch."""
    _, _, seals = _checked(journal)
    _match(journal[2], seals, previous)
    return Anchor(previous.binding, len(seals), seals[-1])


def read_anchored(journal, anchor):
    state, verdict, seals = _checked(journal)
    _match(journal[2], seals, anchor)
    if anchor.count < len(seals):
        raise UnconfirmedTail()
    return state, verdict


def evaluate_anchored(positions, advisers, journals, anchors):
    """One reader per instrument. No automatic enrollment or advancement."""
    expected = dict(anchors)

    def read(path, mark, src):
        return read_anchored((path, mark, src), expected.get(src.symbol))

    return evaluate_versions(positions, advisers, journals, reader=read)

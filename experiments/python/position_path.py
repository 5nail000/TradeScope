"""Dialog 009. Ordered, cost-inclusive USD marks with explicit gap starts."""
from dataclasses import dataclass
from decimal import Decimal as D


@dataclass(frozen=True)
class Mark:
    ms: int
    realized: D
    floating: D | None

    @property
    def value(self):
        return None if self.floating is None else self.realized + self.floating


def evaluate(marks, *, closed, complete=True, ordered=True):
    """Last observed value applies until the next point. Require explicit start and cutoff."""
    marks = list(marks)
    if not marks or any(x.ms>y.ms for x,y in zip(marks,marks[1:])):
        raise ValueError("Invalid timeline")
    if closed and marks[-1].floating != 0:
        raise ValueError("Expected final posting with no open lots")
    final = marks[-1].value
    classification = ("open" if not closed else "win" if final>0 else "loss" if final<0 else "flat")
    duration = marks[-1].ms-marks[0].ms
    values = [x.value for x in marks if x.value is not None]
    result = dict(state=classification, final_usd=final if closed else None, duration_ms=duration,
                  observed_low=min(values,default=None), observed_high=max(values,default=None))
    fields = ("loss_ms","profit_ms","flat_ms","loss_fraction","longest_loss_ms","first_recovery_ms",
              "recovered","below_peak_ms","crossings","loss_usd","peak_usd","drawdown_usd",
              "peak_to_close_ms","low_to_close_ms","capture","giveback_usd","low_before_peak",
              "first_recovery_index","peak_index","low_index","longest_start_index","longest_end_index")
    result.update(dict.fromkeys(fields))
    if not complete or not ordered or len(values)!=len(marks):
        return dict(result, quality="ambiguous" if not ordered else "partial")
    peak = low = drawdown = D(0)
    peak_ms = low_ms = None
    loss = profit = flat = underwater = longest = count = crossings = 0
    recovery = start = None
    previous_sign = 0
    for i, point in enumerate(marks):
        value = point.value
        dt = marks[i+1].ms-point.ms if i+1<len(marks) else 0
        if value > peak:
            peak,peak_ms,peak_index = value,point.ms,i
        if value < low:
            low,low_ms,low_index = value,point.ms,i
        drawdown = max(drawdown,peak-value)
        if value < peak:
            underwater += dt
        sign = (value>0)-(value<0)
        if sign and previous_sign and sign!=previous_sign:
            crossings += 1
        if sign:
            previous_sign = sign
        if value < 0:
            loss += dt
            if start is None:
                start = i
        else:
            if value > 0:
                profit += dt
            else:
                flat += dt
            if start is not None:
                length = point.ms-marks[start].ms
                # Keep the first episode on a tie, including a genuine zero-duration episode.
                if length > longest or result["longest_start_index"] is None:
                    longest = length
                    result.update(longest_start_index=start, longest_end_index=i)
                if recovery is None:
                    recovery = length
                    result["first_recovery_index"] = i
                count += 1
                start = None
    if start is not None:
        length = marks[-1].ms-marks[start].ms
        if length > longest or result["longest_start_index"] is None:
            longest = length
            result.update(longest_start_index=start, longest_end_index=None)
    result.update(quality="complete", loss_ms=loss, profit_ms=profit, flat_ms=flat,
                  loss_fraction=D(loss)/duration if duration else None, longest_loss_ms=longest,
                  first_recovery_ms=recovery, recovered=count, below_peak_ms=underwater, crossings=crossings,
                  loss_usd=-low,peak_usd=peak,drawdown_usd=drawdown)
    if low_ms is not None:
        result["low_index"] = low_index
    if peak_ms is not None:
        result["peak_index"] = peak_index
    if low_ms is not None and peak_ms is not None:
        result["low_before_peak"] = low_index < peak_index
    if closed:
        if peak_ms is not None:
            result.update(peak_to_close_ms=marks[-1].ms-peak_ms, capture=final/peak, giveback_usd=peak-final)
        if low_ms is not None:
            result["low_to_close_ms"] = marks[-1].ms-low_ms
    return result

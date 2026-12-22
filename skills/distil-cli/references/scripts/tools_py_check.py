import copy
import json
import math
import time
from collections import deque

PLAIN_TYPES = (dict, list, str, int, float, bool, type(None))


def check_state(state, max_chars=1_000_000):
    """Raise ValueError at the first break of the contract's State rules."""
    if type(state) is not dict:
        raise ValueError("the state is not a dict")
    seen = set()

    def check_value(value, path):
        if type(value) not in PLAIN_TYPES:
            raise ValueError(f"{path}: {type(value).__name__} is not plain JSON")
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"{path}: {value} is not a finite float")
        if type(value) in (dict, list):
            if id(value) in seen:
                raise ValueError(f"{path}: this dict or list is in the state in two places")
            seen.add(id(value))
        if type(value) is dict:
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError(f"{path}: the key {key!r} is not a str")
                check_value(item, f"{path}[{key!r}]")
        elif type(value) is list:
            for index, item in enumerate(value):
                check_value(item, f"{path}[{index}]")

    check_value(state, "state")
    if (size := len(json.dumps(state))) > max_chars:
        raise ValueError(f"the state is {size} characters, over {max_chars}")


def check_result(result, max_chars=20_000):
    """Raise at a result that the worker turns into a tool error."""
    text = result if type(result) is str else json.dumps(result, default=str)
    if len(text) > max_chars:
        raise ValueError(f"the result is {len(text)} characters, over {max_chars}")


class PortBreak(Exception):
    """A call that the rollout drops or loses, not a tool error that the model sees."""


def fingerprint(value):
    """Return a value that changes when the object, or a container inside it, changes."""
    kind = type(value).__name__
    if isinstance(value, dict):
        return (kind, tuple((fingerprint(k), fingerprint(v)) for k, v in value.items()))
    if isinstance(value, (set, frozenset)):
        return (kind, frozenset(fingerprint(item) for item in value))
    if isinstance(value, (list, tuple, deque)):
        return (kind, tuple(fingerprint(item) for item in value))
    if isinstance(value, bytearray):
        return (kind, bytes(value))
    if isinstance(value, (str, int, float, bytes, type(None))):
        return (kind, value)
    return (kind, id(value))


def snapshot_globals(module):
    """Map each module global to its object and its contents."""
    return {
        name: (id(value), fingerprint(value))
        for name, value in vars(module).items()
        if not name.startswith("__")
    }


def run_call(module, tool_name, state, arguments, call_timeout_s=10, call_cpu_time_s=30):
    """Run one call on a copy of the state, and return the result and the copy."""
    before = snapshot_globals(module)
    trial = copy.deepcopy(state)
    wall_start, cpu_start = time.perf_counter(), time.process_time()
    try:
        result = getattr(module, tool_name)(trial, **arguments)
    finally:
        wall, cpu = time.perf_counter() - wall_start, time.process_time() - cpu_start
        after = snapshot_globals(module)
        if changed := sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n)):
            raise PortBreak(f"{tool_name} changed the module globals {changed}")
        if wall > call_timeout_s or cpu > call_cpu_time_s:
            raise PortBreak(f"{tool_name} took {wall:.1f} s, {cpu:.1f} s of CPU time")
    return result, trial

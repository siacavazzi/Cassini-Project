"""
The pipeline's failure report (Sam 2026-12-12, two days before launch: "make it throw a proper error instead of
swallowing the problem and exporting a bad picture: that's worse than just stopping the pipeline").

The pipeline has many places that catch an error and draw something else instead: a frame SPICE could not place drawn
uncentred, a colour set whose alignment raised drawn gray, a tile whose making raised left out of its mosaic and
movie, a set whose hue registration raised drawn gray. Some of those are a frame's own, legitimate answer (a sky
frame has no body to centre on; a close-up's body centre is off the frame; a body behind the camera), and those stay
quiet, as named outcomes (OUTCOMES). Every other one is a failure: the pipeline or its inputs went wrong (a kernel
missing the moment, a bug raising TypeError), and the picture published in its place is not the one it should be.

record() writes each failure, with the frames it hit and why, to:
  - the item being made (collecting(): prebuild.make counts an item with a failure as an error, written to its
    errors-<phase>.jsonl like any other, so a build's status, the farm's error files and the completeness check count
    it; the build goes on to the next item, so one bad frame never costs a whole run),
  - CASSINI_FAILURES (a .jsonl file) when set, and the process log, always, as a line starting "PIPELINE FAILURE".
Nothing here stops the process: data_source.KernelsMissing and bootleg_autonav.GeometryMissing do that, for a run
whose inputs are wrong as a whole.
"""
import collections
import contextlib
import contextvars
import json
import os
import re
import threading
import time

# errors that are a frame's own answer, not the pipeline's failure: drawn as the named outcome, never counted
OUTCOMES = {
    # a SKY or UNK frame that shows a body, in a group the seen rule could not relabel as one (bootleg_autonav
    # _seen_groups): left as taken (Fable 2026-12-12: 1 of 12 samples would gain from centring; the moons sit near
    # the middle already), named apart so its count is seen
    "seen, not relabelled": "its group not relabelled",
    "unknown target": "Spice returns not found for function: bodn2c",   # SKY, UNK, a star with nothing seen
    "behind the camera": "is behind the camera",
    "close-up": "off the frame (close-up)",
    "not in the index": "not in the index",
}
# SPICE errors for a moment its kernels do not cover: a kernel is missing, never the frame's own answer
COVERAGE = ("SPKINSUFFDATA", "CKINSUFFDATA", "NOFRAMECONNECT", "FRAMEDATANOTFOUND", "NOTINPOINTING", "NOPOINTING")

_item = contextvars.ContextVar("failures_item", default=None)
_lock = threading.Lock()
_counts = {}
_recent = collections.deque(maxlen=20000)   # this process's latest failures (for_frames: a bench check's collect hook)


def outcome(error):
    """The named outcome an error is (a key of OUTCOMES), or None when it is a failure."""
    text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    if any(c in text for c in COVERAGE):
        return None
    if "seen: nothing," in text:
        return "unknown target"   # (the seen rule found no body: nothing to centre)
    for name, mark in OUTCOMES.items():
        if mark in text:
            return name
    return None


def short(error):
    """One line of an error (SPICE's are many lines of banner): its kind and first words."""
    text = error if isinstance(error, str) else f"{type(error).__name__}: {error}"
    m = re.search(r"SPICE\((\w+)\)\s*--\s*\n*\s*(.+)", text)
    if m:
        return f"SPICE({m.group(1)}): {m.group(2).strip()[:160]}"
    return " ".join(text.split())[:200]


def record(kind, error, frames=(), shown="", where=""):
    """A failure: kind (what failed: "centre", "tile", "align", ...), error (the exception or its text), frames (the
    frame ids it hit), shown (what was drawn instead), where (the item or file). Logged, counted, and kept in the item
    being made and in CASSINI_FAILURES."""
    entry = {"t": round(time.time(), 1), "kind": kind, "error": short(error), "frames": list(frames)[:50],
             "shown": shown, "where": where}
    print(f"PIPELINE FAILURE {kind}: {entry['error']} | frames {','.join(entry['frames'][:5])} | drawn instead: "
          f"{shown or '-'}", flush=True)
    with _lock:
        _counts[kind] = _counts.get(kind, 0) + 1
        _recent.append(entry)
    got = _item.get()
    if got is not None:
        got.append(entry)
    path = os.environ.get("CASSINI_FAILURES")
    if path:
        try:
            with _lock, open(path, "a") as fh:
                fh.write(json.dumps(entry) + "\n")
        except OSError as e:   # (a report that cannot be written is said in the log: the line above has it)
            print(f"PIPELINE FAILURE report not written to {path}: {e}", flush=True)
    return entry


def centre(error, frames, shown="the frame as taken, uncentred", where=""):
    """A frame SPICE could not place: recorded unless the error is a named outcome (OUTCOMES). Returns the outcome's
    name, or None when it was recorded as a failure."""
    name = outcome(error)
    if name is None:
        record("centre", error, frames, shown, where)
    return name


@contextlib.contextmanager
def collecting():
    """The failures recorded while an item is made (this thread and the context it hands its work): yields the list."""
    got = []
    token = _item.set(got)
    try:
        yield got
    finally:
        _item.reset(token)


def for_frames(frames):
    """This process's recorded failures that hit any of frames (or any of them when frames is None)."""
    want = None if frames is None else set(frames)
    with _lock:
        return [e for e in _recent if want is None or want & set(e["frames"])]


def counts():
    """{kind: failures recorded by this process}."""
    with _lock:
        return dict(_counts)


def summary(entries):
    """One line for an item's failures: 'centre x2 (SPICE(SPKINSUFFDATA): ...); tile x1 (...)'."""
    by = {}
    for e in entries:
        by.setdefault(e["kind"], []).append(e)
    return "; ".join(f"{k} x{len(v)} ({v[0]['error'][:120]})" for k, v in by.items())

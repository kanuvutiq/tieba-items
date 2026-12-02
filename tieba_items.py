#!/usr/bin/env python3
"""tieba_items.py - the seeder half of a two-stage ArchiveTeam project.

`tieba-grab`'s `pipeline.py` is stage two: it consumes `thread:<tid>` items
a tracker hands it. This is stage one.

Discovery vector: Baidu Tieba thread ids are a flat, global, sequential
integer space shared across every forum on the site -- confirmed live:
three consecutive ids (e.g. ...150/...152/...154) belonged to three
completely unrelated forums in testing, and the current "latest threads"
feed of an active forum returns ids whose own embedded create_time matches
the literal current date. This is the same discovery pattern this
warrior's bowlroll.net/deviantart.com siblings use for their own
sequential id spaces, just at a much larger scale.

Frontier detection: the highest tid among a very active forum's
newest-first thread listing, plus a safety margin -- the same
"recent-activity feed as a frontier proxy, not an authoritative counter"
approach the bowlroll.net seeder uses, for the same reason: a feed is a
snapshot, not a live counter, so the margin covers whatever landed between
detection and the real current maximum.

**Scale, stated plainly, not hidden**: a 30-id uniform random sample across
the full detected range (done for this project's SUBMISSION.md) found
roughly 1 in 6 ids (16.7%) resolve to a currently-fetchable thread --
scaled against an ~1.125x10^10 frontier at the time this was written, that
is on the order of **1.8 billion threads**, each potentially many pages of
posts. This is not a corpus any single operator or even a modest warrior
fleet finishes quickly -- the same honest framing this warrior's
deviantart-items seeder gives its own, comparably enormous id space.
`--order shuffle` exists so a partial run samples broadly rather than being
permanently biased toward old (or new) ids.

This vendors its own minimal copy of the protobuf schemas needed just for
frontier detection and existence-checking (see `tbproto_items/`) rather
than importing `tieba-grab`'s own `tbproto` package -- the seeder and the
grab pipeline are two independently-installable repos, the same
convention this warrior's other item/grab pairs follow (neither depends
on the other's internals).

Examples:
  python3 tieba_items.py --survey
  python3 tieba_items.py --out items.txt --state state.json --limit 5000
  python3 tieba_items.py --out items.txt --state state.json --order shuffle --seed 1 --limit 5000
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tbproto_items.get_threads import FrsPageReqIdl_pb2, FrsPageResIdl_pb2
from tbproto_items.get_posts import PbPageReqIdl_pb2, PbPageResIdl_pb2

BASE = "https://tiebac.baidu.com"
UA = "tieba-items/0.1"
CLIENT_VERSION = "12.64.1.1"
BOUNDARY = "-*endfield-"
# A large, perpetually-active forum used purely as a frontier-detection
# proxy (its newest thread's id approximates "the current global tid
# ceiling", since ids are a shared global space -- see module docstring).
# Not itself a scope restriction: seeded ids are swept across the WHOLE
# space, not limited to this forum.
FRONTIER_FORUM = "NBA"


def _multipart_body(payload):
    return (
        ("--%s\r\n"
         "Content-Disposition: form-data; name=\"data\"; filename=\"file\"\r\n"
         "Content-Type: application/octet-stream\r\n\r\n" % BOUNDARY
        ).encode("utf-8")
        + payload + ("\r\n--%s--\r\n" % BOUNDARY).encode("utf-8")
    )


def _post(url, payload, retries=4, log=print):
    body = _multipart_body(payload)
    last_exc = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=body, method="POST", headers={
                "User-Agent": UA,
                "Content-Type": "multipart/form-data; boundary=" + BOUNDARY,
                "x_bd_data_type": "protobuf",
            })
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read()
        except Exception as exc:
            last_exc = exc
            log("retrying %s after %s" % (url, exc))
            time.sleep(3.0 * (attempt + 1))
    raise last_exc


def detect_frontier(log=print, margin=2_000_000):
    """The highest tid in FRONTIER_FORUM's newest-first thread listing,
    plus a safety margin for activity between detection and a real run."""
    req = FrsPageReqIdl_pb2.FrsPageReqIdl()
    req.data.common._client_type = 2
    req.data.common._client_version = CLIENT_VERSION
    req.data.kw = FRONTIER_FORUM
    req.data.pn = 0
    req.data.rn = 30
    req.data.rn_need = 35
    req.data.sort_type = 1   # newest-created first
    body = _post(BASE + "/c/f/frs/page?cmd=301001", req.SerializeToString(), log=log)
    res = FrsPageResIdl_pb2.FrsPageResIdl()
    res.ParseFromString(body)
    if res.error.errorno:
        raise RuntimeError("could not determine the current tid frontier: "
                           "%s" % res.error.errmsg)
    ids = [t.id for t in res.data.thread_list]
    if not ids:
        raise RuntimeError("could not determine the current tid frontier: "
                           "no threads returned for forum %r" % FRONTIER_FORUM)
    frontier = max(ids) + margin
    log("detected tid frontier: max seen %d (+%d margin) = %d"
       % (max(ids), margin, frontier))
    return frontier


def thread_exists(tid, log=print):
    """A cheap existence check (rn=1, no comments) -- used only by
    --survey's density sample, not by the main seeding path (which hands
    every id in range to the tracker regardless, the same "let the grab
    pipeline discover and record the real outcome" principle as this
    warrior's other seeders)."""
    req = PbPageReqIdl_pb2.PbPageReqIdl()
    req.data.common._client_type = 2
    req.data.common._client_version = CLIENT_VERSION
    req.data.kz = tid
    req.data.pn = 1
    req.data.rn = 2
    req.data.r = 0
    body = _post(BASE + "/c/f/pb/page?cmd=302001", req.SerializeToString(), log=log)
    res = PbPageResIdl_pb2.PbPageResIdl()
    res.ParseFromString(body)
    return res.error.errorno == 0


def load_state(path):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    else:
        state = {}
    state.setdefault("last_tid", 0)
    return state


def save_state(path, state):
    if not path:
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="append thread:<tid> lines here")
    ap.add_argument("--state", help="JSON file tracking the last tid "
                    "seeded, so a re-run continues instead of starting over")
    ap.add_argument("--start", type=int, help="first tid (default: resume "
                    "from --state, or 1)")
    ap.add_argument("--end", type=int, help="last tid, inclusive (default: "
                    "auto-detect the current frontier)")
    ap.add_argument("--limit", type=int, default=10000,
                    help="stop after this many ids (default: 10000)")
    ap.add_argument("--order", choices=["index", "shuffle"], default="index")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--survey", action="store_true",
                    help="report the detected range and a live density "
                    "sample (30 random ids), write nothing")
    ap.add_argument("--survey-sample-size", type=int, default=30)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    log = (lambda *a: None) if args.quiet else (lambda m: print(m, file=sys.stderr))

    state = load_state(args.state)
    start = args.start if args.start is not None else state["last_tid"] + 1
    end = args.end if args.end is not None else detect_frontier(log=log)

    if args.survey:
        rng = random.Random(0)
        sample = rng.sample(range(1, end), min(args.survey_sample_size, end - 1))
        ok = 0
        for tid in sample:
            if thread_exists(tid, log=log):
                ok += 1
            time.sleep(0.2)
        density = ok / len(sample)
        print("tid range [1, %d]: %d/%d sampled exist (%.1f%% density) "
              "-> estimated ~%.2e real threads"
              % (end, ok, len(sample), density * 100, density * end))
        return 0

    ids = list(range(start, end + 1))
    if args.order == "shuffle":
        random.Random(args.seed).shuffle(ids)
    ids = ids[:args.limit]

    if not ids:
        log("nothing to seed: tid range [%d, %d] is empty" % (start, end))
        return 0

    if args.out:
        with open(args.out, "a", encoding="utf-8") as fh:
            for i in ids:
                fh.write("thread:%d\n" % i)
    else:
        for i in ids:
            print("thread:%d" % i)

    # Same rule as bowlroll-items: only a contiguous INDEX-order sweep
    # advances the resume mark. A shuffled sampling run is for coverage,
    # not the real seed, and must not silently skip a range.
    if args.order == "index":
        state["last_tid"] = max(ids)
        save_state(args.state, state)

    log("seeded %d tid(s): thread:%d .. thread:%d"
       % (len(ids), min(ids), max(ids)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

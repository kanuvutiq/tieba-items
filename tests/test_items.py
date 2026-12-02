#!/usr/bin/env python3
"""Unit tests for tieba_items.py (no network needed)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir))
import tieba_items as TI
from tbproto_items.get_threads import FrsPageResIdl_pb2
from tbproto_items.get_posts import PbPageResIdl_pb2


def test_detect_frontier():
    res = FrsPageResIdl_pb2.FrsPageResIdl()
    res.error.errorno = 0
    for tid in (100, 500, 300):
        t = res.data.thread_list.add()
        t.id = tid
    body = res.SerializeToString()

    real = TI._post
    TI._post = lambda url, payload, **kw: body
    try:
        frontier = TI.detect_frontier(log=lambda *_: None, margin=50)
    finally:
        TI._post = real
    assert frontier == 550   # max(100,500,300) + 50 margin
    print("test_items: detect_frontier takes the highest tid seen plus "
          "the safety margin")


def test_thread_exists():
    ok_res = PbPageResIdl_pb2.PbPageResIdl()
    ok_res.error.errorno = 0
    bad_res = PbPageResIdl_pb2.PbPageResIdl()
    bad_res.error.errorno = 4

    real = TI._post
    TI._post = lambda url, payload, **kw: ok_res.SerializeToString()
    try:
        assert TI.thread_exists(123, log=lambda *_: None) is True
    finally:
        TI._post = real
    TI._post = lambda url, payload, **kw: bad_res.SerializeToString()
    try:
        assert TI.thread_exists(999, log=lambda *_: None) is False
    finally:
        TI._post = real
    print("test_items: thread_exists reads error.errorno == 0 as existing")


def test_state_roundtrip():
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "state.json")
    state = TI.load_state(path)
    assert state == {"last_tid": 0}
    state["last_tid"] = 42
    TI.save_state(path, state)
    reloaded = TI.load_state(path)
    assert reloaded == {"last_tid": 42}
    print("test_items: state save/load round-trips")


def test_main_seeds_a_range_and_advances_state():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state_path = os.path.join(tmp, "state.json")
    rc = TI.main(["--start", "10", "--end", "13", "--out", out,
                 "--state", state_path, "--limit", "100", "--quiet"])
    assert rc == 0
    lines = open(out).read().splitlines()
    assert lines == ["thread:10", "thread:11", "thread:12", "thread:13"]
    state = TI.load_state(state_path)
    assert state["last_tid"] == 13
    print("test_items: main() seeds a given range and advances the "
          "resume mark on an index-order run")


def test_main_shuffle_does_not_advance_state():
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "items.txt")
    state_path = os.path.join(tmp, "state.json")
    rc = TI.main(["--start", "10", "--end", "20", "--out", out,
                 "--state", state_path, "--order", "shuffle", "--seed", "1",
                 "--limit", "100", "--quiet"])
    assert rc == 0
    state = TI.load_state(state_path)
    assert state["last_tid"] == 0   # unchanged -- shuffle must not advance it
    print("test_items: a shuffled sampling run never advances the resume "
          "mark, so nothing gets silently skipped")


def main():
    test_detect_frontier()
    test_thread_exists()
    test_state_roundtrip()
    test_main_seeds_a_range_and_advances_state()
    test_main_shuffle_does_not_advance_state()
    print("test_items: all passed")


if __name__ == "__main__":
    main()

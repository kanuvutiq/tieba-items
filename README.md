# tieba-items

The seeder half of a two-stage ArchiveTeam-style project for
[Baidu Tieba](https://tieba.baidu.com/) (百度贴吧).
[`tieba-grab`](https://github.com/snavorious/tieba-grab)'s `pipeline.py` is
stage two: it consumes `thread:<tid>` items a tracker hands it. This is
stage one.

## Discovery vector

Baidu Tieba thread ids are a flat, global, sequential integer space shared
across every forum on the site -- confirmed live: three consecutive ids
can belong to three completely unrelated forums, and a very active forum's
newest-thread id matches the literal current date (confirmed: a real tid
of magnitude ~1.125×10^10 with an embedded creation timestamp matching the
day this was tested). This seeder sweeps that space directly, the same
pattern as this warrior's bowlroll.net/deviantart.com siblings use for
their own sequential id spaces.

```
python3 tieba_items.py --survey
python3 tieba_items.py --out items.txt --state state.json --limit 5000
python3 tieba_items.py --out items.txt --state state.json --order shuffle --seed 1 --limit 5000
```

`--state` tracks the last tid seeded, so a re-run continues a sweep
instead of restarting it; `--end` auto-detects the current frontier (the
highest tid seen in a very active forum's newest-thread listing, plus a
safety margin) when not given explicitly.

## Scale -- stated plainly

A live 30-id random sample across the full detected id space found 16.7%
density (5/30 ids resolve to a currently-fetchable thread). Scaled against
the ~1.125×10^10 frontier measured at the time this was written, that is
on the order of **1.8 billion threads** -- a DeviantArt-scale (or larger)
corpus. `--order shuffle` exists specifically so a partial run (the
realistic outcome for most of this space, for a long time) samples broadly
rather than being permanently biased toward one end of the range. See
`tieba-grab`'s `SUBMISSION.md` §2 for the full methodology.

**What this is not**: a guarantee every id in range exists or is
reachable -- deleted threads, ids that were never assigned, and (per
`tieba-grab`'s README) the documented 2017-cutoff history are all
expected, normal outcomes the grab pipeline discovers and records, not
failures of this seeder. Every id is handed to the tracker regardless of
any pre-check; `thread_exists()` here is used only by `--survey`'s density
sample, never to filter what gets seeded.

This vendors its own minimal copy of the protobuf schemas it needs
(`tbproto_items/`, from [aiotieba](https://github.com/Starry-OvO/aiotieba),
public domain) rather than depending on `tieba-grab`'s own `tbproto`
package -- the seeder and the grab pipeline are independently-installable
repos, neither depending on the other's internals.

## Tests

```
pip install protobuf
python3 tests/test_items.py
```

Fully offline -- mocks every HTTP call.

## License

MIT.

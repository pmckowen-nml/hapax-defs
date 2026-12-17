# Vendored data (do not edit by hand; run scripts/update_data.py)

| Dir | Source | Pin | License |
|---|---|---|---|
| midi-guide/ | github.com/pencilresearch/midi (midi.guide) | 809da9bcd810a7a8d2b8ddf55cc734a404e583f4 | CC-BY-SA-4.0: derived definitions credit it and are CC-BY-SA |
| endlesscoil/ | github.com/endlesscoil/hapax-instruments | fd4d9dfbd9bbffdc59710df2f6af3a69a82eccc6 | CC0-1.0 |

Squarp's official template and examples (squarp.net/hapax/instr_def/) are not
redistributed here; `python scripts/update_data.py --squarp` fetches them into
`data/squarp/`, which git ignores.

Everything under `data/` keeps its upstream licence (see each directory's LICENSE).
The code of this project is MIT; the data is not.

midi.guide devices: 455 CSVs. endlesscoil definitions: 155.

"""Vendor the pinned data sources into data/ (run in a container, commit the result).

    python scripts/update_data.py            # re-vendor at the pinned commits below
    python scripts/update_data.py --latest   # bump each pin to upstream HEAD, then vendor

    python scripts/update_data.py --squarp   # also fetch Squarp's official files (not committed)

Bumping a pin = edit the constant (or run --latest), re-run, review the diff, commit.
The tests then fail if a device stops validating, so broken upstream data is caught
before it is committed.

Squarp's official template and examples are not redistributed in this repo: their
licence is not stated. ``--squarp`` downloads them into data/squarp/ (git-ignored)
so the official-examples test can run locally.
"""
from __future__ import annotations

import argparse
import io
import json
import shutil
import tarfile
import urllib.request
from pathlib import Path

SELF = Path(__file__).resolve()
ROOT = SELF.parents[1] / "data"
MIDI_GUIDE = ("pencilresearch/midi", "809da9bcd810a7a8d2b8ddf55cc734a404e583f4")
ENDLESSCOIL = ("endlesscoil/hapax-instruments", "fd4d9dfbd9bbffdc59710df2f6af3a69a82eccc6")
SQUARP = ["template.txt", "Waldorf_blofeld.txt", "Squarp_Rample.txt", "Circuit_Tracks_Synth.txt",
          "NordDrum3P_global_mode.txt"]
_UA = {"User-Agent": "hapax-defs/update_data"}


def _tarball(repo: str, sha: str) -> tarfile.TarFile:
    url = f"https://codeload.github.com/{repo}/tar.gz/{sha}"
    with urllib.request.urlopen(url, timeout=120) as r:
        return tarfile.open(fileobj=io.BytesIO(r.read()), mode="r:gz")


def _extract(repo: str, sha: str, dest: Path, suffixes: tuple[str, ...]) -> int:
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    n = 0
    with _tarball(repo, sha) as tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            rel = Path(*Path(m.name).parts[1:])
            if rel.name.upper().startswith("LICENSE") or rel.suffix.lower() in suffixes:
                out = dest / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(tf.extractfile(m).read())
                n += rel.suffix.lower() in suffixes
    return n


def resolve_head(repo: str) -> str:
    """The current default-branch HEAD sha for a GitHub repo (unauthenticated)."""
    def _get(path: str) -> dict:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}{path}", headers=_UA)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    branch = _get("")["default_branch"]
    return _get(f"/commits/{branch}")["sha"]


def bump_pin(name: str, repo: str, old_sha: str, path: Path = SELF) -> str:
    """Resolve upstream HEAD; if it moved, rewrite the pin constant in ``path`` and
    return the new sha. Best-effort: on any lookup failure keep the old pin (a
    weekly network blip must not fail the re-vendor / validation gate)."""
    try:
        new_sha = resolve_head(repo)
    except Exception as exc:  # best-effort pin refresh: a blip must not fail the run
        print(f"{name}: could not resolve upstream HEAD ({exc}); keeping pin {old_sha[:12]}")
        return old_sha
    if new_sha == old_sha:
        print(f"{name}: up to date at {old_sha[:12]}")
        return old_sha
    src = path.read_text()
    if f'"{old_sha}"' not in src:
        print(f"{name}: pin {old_sha[:12]} not found in {path.name}; keeping it")
        return old_sha
    path.write_text(src.replace(f'"{old_sha}"', f'"{new_sha}"'))
    print(f"{name}: {old_sha[:12]} -> {new_sha[:12]} (pin bumped in {path.name})")
    return new_sha


def fetch_squarp() -> None:
    sq = ROOT / "squarp"
    sq.mkdir(parents=True, exist_ok=True)
    for name in SQUARP:
        with urllib.request.urlopen(f"https://squarp.net/hapax/instr_def/{name}", timeout=60) as r:
            (sq / name).write_bytes(r.read())
    print(f"squarp {len(SQUARP)} files -> {sq} (not committed)")


def main(latest: bool = False) -> None:
    mg_repo, mg_sha = MIDI_GUIDE
    ec_repo, ec_sha = ENDLESSCOIL
    if latest:
        mg_sha = bump_pin("MIDI_GUIDE", mg_repo, mg_sha)
        ec_sha = bump_pin("ENDLESSCOIL", ec_repo, ec_sha)
    n1 = _extract(mg_repo, mg_sha, ROOT / "midi-guide", (".csv",))
    n2 = _extract(ec_repo, ec_sha, ROOT / "endlesscoil", (".txt",))
    (ROOT / "SOURCES.md").write_text(f"""# Vendored data (do not edit by hand; run scripts/update_data.py)

| Dir | Source | Pin | License |
|---|---|---|---|
| midi-guide/ | github.com/{mg_repo} (midi.guide) | {mg_sha} | CC-BY-SA-4.0: derived definitions credit it and are CC-BY-SA |
| endlesscoil/ | github.com/{ec_repo} | {ec_sha} | CC0-1.0 |

Squarp's official template and examples (squarp.net/hapax/instr_def/) are not
redistributed here; `python scripts/update_data.py --squarp` fetches them into
`data/squarp/`, which git ignores.

Everything under `data/` keeps its upstream licence (see each directory's LICENSE).
The code of this project is MIT; the data is not.

midi.guide devices: {n1} CSVs. endlesscoil definitions: {n2}.
""")
    print(f"midi.guide {n1} csv, endlesscoil {n2} txt")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--latest", action="store_true",
                    help="bump each pin to upstream default-branch HEAD before vendoring")
    ap.add_argument("--squarp", action="store_true",
                    help="only fetch Squarp's official template + examples into data/squarp/")
    args = ap.parse_args()
    if args.squarp:
        fetch_squarp()
    else:
        main(latest=args.latest)

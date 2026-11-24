#!/usr/bin/env python3
"""Refresh tools/drop-blobs.txt from the vendor image's file list.

A file must not be shipped by both the platform and our blob tree: it either
clashes as a module (Kati "already defined") or as an install target
("overriding commands"). This script records every stock vendor path that the
platform itself installs into the vendor image; gen-blobs.py then leaves those
paths out of the extracted blob list.

The input is the *image*, not Soong's rule database:

  out/target/product/<device>/installed-files-vendor.txt
      one "<size>  /vendor/path" line per file in the vendor image, written by
      every vendor build.

  out/soong/installs-<product>.mk must NOT be used: it is the install-rule
  database and contains a rule for every module that could be installed for
  the product under some configuration. Intersecting with it marks ~140 paths
  as conflicts that the platform never actually installs (vndservicemanager,
  libhidltransport, ...), and because those paths are then also removed from
  the blob list they end up in no image at all.

Regenerate after a vendor build (needs installed-files-vendor.txt from a run
that got past the image step):

    python3 tools/filter-conflicts.py
    python3 tools/gen-blobs.py
    python3 tools/prune-blobs.py
    PYTHONPATH=../../../tools/extract-utils python3 extract-files.py \
        --keep-dump <dump>

Iterate: build the vendor, re-run this, un-drop any path the script no longer
reports, rebuild.
"""
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
TARGET_DEVICE = os.environ.get("BORATF_TARGET_DEVICE", "boratf")
INSTALLED = os.environ.get(
    "BORATF_INSTALLED_FILES",
    os.path.join(ANDROID_ROOT, "out", "target", "product", TARGET_DEVICE,
                 "installed-files-vendor.txt"),
)
STOCK = os.environ.get(
    "BORATF_STOCK_PATHS", os.path.join(HERE, "stock", "stock-vendor-paths.txt")
)
PROPRIETARY = os.path.join(HERE, "..", "proprietary-files.txt")
DROP_FILE = os.path.join(HERE, "drop-blobs.txt")

HEADER = """# Files the platform itself installs to the vendor partition. Our blob tree
# must not ship them: Kati/fsgen refuse duplicate installs.
#
# Computed by tools/filter-conflicts.py from the *vendor image* file list
# (out/target/product/<device>/installed-files-vendor.txt, i.e. what the build
# really installs), NOT from out/soong/installs-<product>.mk. That file is
# Soong's install-rule database: it has a rule for every module that could be
# installed, so using it marks ~140 paths as "conflicts" that the platform
# never installs, and those blobs then end up in no image at all (that is what
# removed vndservicemanager, libhidltransport, hwcomposer's libprocessgroup
# dependencies, ... from the first custom vendor builds).
#
# Re-run after a vendor build when the platform install set changes:
#     python3 tools/filter-conflicts.py
#     python3 tools/gen-blobs.py
#     python3 tools/prune-blobs.py
#     PYTHONPATH=../../../tools/extract-utils python3 extract-files.py --keep-dump <dump>
"""


def installed_paths():
    """Relative vendor/ paths present in the vendor image."""
    paths = set()
    with open(INSTALLED, errors="replace") as f:
        for line in f:
            line = line.rstrip("\r\n")
            m = re.match(r"\s*\d*\s+(/vendor/\S+)", line)
            if m:
                paths.add(m.group(1)[len("/vendor/"):])
                continue
            # tolerate a bare path list as well
            m = re.match(r"\s*(?:/vendor/)?(\S+)", line)
            if m and m.group(1).startswith("vendor/"):
                paths.add(m.group(1)[len("vendor/"):])
    return paths


def stock_paths():
    """All stock vendor paths (vendor/...)."""
    out = []
    with open(STOCK) as f:
        for line in f:
            line = line.strip()
            if line.startswith("vendor/"):
                out.append(line[len("vendor/"):])
    return out


def our_blob_paths():
    """Paths proprietary-files.txt already extracts (the blob tree's own files).

    A path in the image that is also in this list came from the blob tree, not
    from the platform. A path can never be both, because a duplicate install
    fails the build.
    """
    out = set()
    with open(PROPRIETARY) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            src = line.split(";")[0].split(":")[0]
            if src.startswith("vendor/"):
                out.add(src[len("vendor/"):])
    return out


def candidate_paths():
    """Stock paths gen-blobs.py would consider shipping (its own exclusions
    applied), minus the ones it renames to a different install path."""
    spec = importlib.util.spec_from_file_location(
        "gen_blobs", os.path.join(HERE, "gen-blobs.py")
    )
    gen_blobs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen_blobs)
    return [
        p for p in stock_paths()
        if not gen_blobs.drop("vendor/" + p) and "vendor/" + p not in gen_blobs.RENAMES
    ]


def main():
    if not os.path.exists(INSTALLED):
        sys.exit(f"missing vendor image file list: {INSTALLED} (run a vendor build first)")

    installed = installed_paths()
    candidates = candidate_paths()
    ours = our_blob_paths()
    conflicts = sorted(p for p in candidates if p in installed and p not in ours)

    existing = set()
    if os.path.exists(DROP_FILE):
        with open(DROP_FILE) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#"):
                    existing.add(line)

    updated = {"vendor/" + rel for rel in conflicts}
    new = sorted(updated - existing)
    stale = sorted(existing - updated)

    with open(DROP_FILE, "w") as f:
        f.write(HEADER)
        for path in sorted(updated):
            f.write(path + "\n")

    print(f"vendor image files: {len(installed)}")
    print(f"blob candidates: {len(candidates)}")
    print(f"conflicts (platform installs): {len(updated)}")
    print(f"new: {len(new)}   no longer conflicts (un-dropped): {len(stale)}")
    for path in new:
        print("  +", path)
    for path in stale:
        print("  -", path)
    print(f"drop-blobs.txt: {len(updated)} entries")


if __name__ == "__main__":
    sys.exit(main())

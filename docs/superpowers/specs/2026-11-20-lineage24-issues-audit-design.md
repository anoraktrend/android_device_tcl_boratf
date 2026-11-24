# LineageOS 24 boratf: Issue Audit & Fix Design

**Date**: 2026-11-20
**Repo**: `device/tcl/boratf` (branch `lineage-24.0`)
**Scope**: tree + build fixes only — no flashing, no device testing

## Intent

The boratf LineageOS 24 ROM builds (images exist) but does not boot, and the
tree carries a large uncommitted change set from today's VINTF/manifest work.
Before any further flash attempt, we want a *proven* tree state: a baseline
build that is green, an issue register where every entry has evidence, and the
tree-level fixes applied and verified by a second build.

The existing `bootability_audit.md` (2026-11-20) is the starting point but is
partly stale — it claims binder is missing from the kernel config when the
built `.config` has `CONFIG_ANDROID_BINDER_IPC=y` with
`BINDER_DEVICES="binder,hwbinder,vndbinder"`.

## Goals

1. Prove the current (uncommitted) tree state builds: one baseline `m` build.
2. Produce an issue register in `bootability_audit.md`: every issue with an
   ID, severity, evidence, proposed fix, and status.
3. Apply tree-level fixes in priority order (list below).
4. Verify with one final build that the fixed tree is green and the image set
   is internally consistent (super/vbmeta regenerated after their inputs —
   stale ones are deleted pre-build so ninja must relink them).

## Non-goals / anti-goals

- **No flashing, no adb/fastboot testing.** Device currently runs a known-good
  stock-vendor + TDA GSI + custom-kernel setup; that stays untouched.
- **No forcing `otapackage`.** It is unavailable by design (see below);
  patching `build/make` to enable it is out of scope unless separately
  requested.
- No kernel module ABI-check bypasses; no Megvii/Face++ blobs (LineageOS
  prohibited-files policy); no vendor partition backups, signing keys, or
  generated images committed to git.

## Constraints

- Each full build costs ~40 min (~30 min soong analysis). **Budget: two
  planned builds** (baseline + final) **plus one contingency build** if the
  final build is red — max 3 total. Verification work that needs no build
  runs while the baseline build runs in the background.
- **Red-build policy (user decision, 2026-11-20):** fix forward, preserving
  all uncommitted work — but if the baseline build fails and today's
  uncommitted VINTF/manifest changes are the root cause, reverting parts of
  them back to `0c0008a` is authorized. `git diff` is snapshotted before any
  revert either way.
- Only two repos change: `device/tcl/boratf` (most fixes) and
  `kernel/tcl/boratf` (defconfig gaps). `build/make` is read-only here.
- Device is not connected; nothing in the plan depends on hardware.

## Approaches considered

- **A (chosen): evidence-first audit, then fixes.** Baseline build →
  no-device verification pass → issue register → prioritized fixes → final
  build. Everything documented is proven; every fix is verified.
- **B: fast path — fix only known issues.** Cheapest, but skips verification
  of today's 341-line `manifest.xml` rewrite and other uncommitted work,
  exactly where a new issue would hide.
- **C: deep clean-room — A plus re-deriving partition geometry, blob closure
  and sepolicy from the stock dump.** Much is already documented in
  `README.md`; doubles build cost for little new information.

## Known facts (established during recon, 2026-11-20)

- `m otapackage` fails with `unknown target "otapackage"` because
  `PRODUCT_BUILD_RECOVERY_IMAGE := false` leaves `recovery_fstab` empty, so
  `build/make/core/Makefile` sets `build_ota_package := false` and the phony
  target is never defined. Correct target for this tree is plain `m`.
- Artifacts are inconsistent: `super.img` and `vbmeta.img` are from Nov 15,
  while `system.img` (Nov 16) and `vendor/product/odm/boot` (Nov 18) are
  newer. A plain `m` alone does **not** resolve this (ninja skips relinking
  unchanged outputs), so stale `super.img`/`vbmeta*.img` are deleted before
  the final build to force regeneration; flashing the current mixed set
  would break dm-verity (stale vbmeta descriptors).
- Built `.config` (regenerated 2026-11-20 22:49): binder fully enabled;
  `CONFIG_DEVTMPFS` and `CONFIG_FHANDLE` unset; neither appears in
  `bora_tf_live_defconfig`.
- `device/tcl/boratf` has 13 modified + 5 untracked files, uncommitted
  (including `manifest.xml`, `device.mk` SHIP_API changes, `rootdir/`,
  `proprietary-files-*.txt`).

## The how (phases)

### Phase 0 — Baseline build

Snapshot the uncommitted work first: `git -C device/tcl/boratf diff > docs/…/baseline-uncommitted.patch`
(plus `git status` for untracked files), so any later revert is reversible.
Then kick off plain `m` in the background from the current tree, logging to
`out/baseline-build-2026-11-20.log`. Do not modify tree files while it runs
(reads are fine). Green baseline = current uncommitted state is coherent;
red = capture the failure as issue #1, trace the root cause, and apply the
red-build policy (fix forward; revert-to-`0c0008a` of the offending
uncommitted changes is authorized if they are the cause).

### Phase 1 — Verification pass (runs concurrently with Phase 0)

No-device checks, each producing evidence for the register:

1. `host_init_verifier` over **all** init rc files (audit says 3 of 8 fixed;
   verify the remaining 5 and any rc files added by today's `rootdir/` work).
2. Defconfig vs `.config` diff: extract boot-relevant options (`DEVTMPFS`,
   `FHANDLE`, binder, `TMPFS`, AVB, dm-verity, f2fs/ext4) and diff
   `bora_tf_live_defconfig` against `out/.../KERNEL_OBJ/.config`.
3. **Validate the audit's kernel-gap claims against source**: check whether
   AOSP first-stage init requires `CONFIG_DEVTMPFS` (it mounts devtmpfs) and
   what breaks without `CONFIG_FHANDLE`. Claims get marked *confirmed* or
   *refuted* with the source citation — no fixes on assumption.
4. Artifact consistency: before the final build, **delete the stale
   `super.img` and `vbmeta*.img`** from `out/target/product/boratf/` so ninja
   must regenerate them (plain `m` skips relinking unchanged outputs —
   timestamps alone would stay stale through a green build). Confirm
   `vbmeta_system.img` / `vbmeta_vendor.img` (README flash commands
   reference them) exist in `out/target/product/boratf/`.
5. VINTF: confirm `checkvintf` passes within the build; note any HAL entries
   in today's `manifest.xml` rewrite that duplicate stock vendor fragments.
6. Sweep for additional issues: partition-size guards (`BOARD_SUPER_PARTITION_*`
   vs A-only lpmake), `PRODUCT_SHIPPING_API_LEVEL := 33` side effects
   (re-enabled shipping gates), vendor prop generation output, sepolicy
   neverallows, `fstab` first_stage_mount/AVB flags, stale references to
   removed files.
7. Repo hygiene: `tools/__pycache__/` must not be committed (add to
   `.gitignore` or remove); untracked `rootdir/` and `proprietary-files-*.txt`
   are intentional and get committed.

### Phase 2 — Issue register

Restructure `bootability_audit.md` as the single living register (no second
doc):

```
| ID | Severity | Issue | Evidence | Fix | Status |
```

Severity: *blocker* (prevents build/boot) / *major* (degrades function) /
*minor* (hygiene). Status: *open / fixed / verified / refuted*. The stale
binder claim gets corrected in place with a refuted note. Sections 2–8 of the
current audit are kept as reference material under the register.

### Phase 3 — Fixes (priority order)

1. **Commit the pending work** once Phase 0 proves it green — logical
   commits (VINTF/manifest; shipping-API + vndservicemanager; fstab/rootdir;
   tooling/props), matching the existing commit style
   (`boratf: <lowercase summary>`).
2. **Kernel defconfig gaps** — only for options Phase 1 confirms as needed:
   add `CONFIG_DEVTMPFS=y` (and `CONFIG_FHANDLE=y` if confirmed) to
   `bora_tf_live_defconfig` in `kernel/tcl/boratf`, commit there.
   Unconfirmed options are documented as refuted, not "fixed".
3. **`otapackage` confusion** — document in `README.md` Building section:
   use `m`; `m otapackage` is unavailable while recovery image building is
   off. Include the mechanism in one line so it is not re-discovered.
4. **Stale artifacts** — resolved by the Phase 4 rebuild; add a one-line
   flashing caveat to `README.md`: never flash a `super.img`/`vbmeta.img`
   older than the newest partition image in `out/`.
5. **Register write-up** — final `bootability_audit.md` with all statuses
   filled from actual evidence.

### Phase 4 — Final verification build

Delete stale `super.img`/`vbmeta*.img` first (see Phase 1.4), then plain `m`
again. Green + all Phase 1 checks re-run where affected (rc verifier,
defconfig diff, artifact timestamps) = done. Red = the failure becomes a new
register entry and the red-build policy applies: fix forward within the same
plan, with **one contingency build** authorized to verify the fix (max 3
builds total); reverting uncommitted changes to `0c0008a` remains available
if they are the root cause.

### Repo hygiene

Commit `device/tcl/boratf` work on `lineage-24.0` (origin
`github.com/anoraktrend/android_device_tcl_boratf`). Kernel defconfig commit
goes on `kernel/tcl/boratf`'s current branch. No pushes without the user
saying so.

## What's left to the builder

- Exact host_init_verifier invocation and any rc fixes it reveals.
- The defconfig-vs-`.config` diff details and which options survive the
  evidence check in item Phase 1.3.
- Commit split boundaries (must stay buildable at each commit only where
  cheap; otherwise commit as one coherent set and note it).
- Any issues the Phase 1 sweep turns up that are not on this list — they get
  register entries and a severity, not silent fixes.

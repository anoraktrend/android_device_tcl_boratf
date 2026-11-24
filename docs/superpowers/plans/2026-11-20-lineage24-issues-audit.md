# LineageOS 24 boratf Issue Audit & Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove the current boratf tree state builds, produce an evidence-backed issue register in `bootability_audit.md`, apply tree-level fixes, and verify everything with a final green build — without ever touching the device.

**Architecture:** Two builds total (baseline, final) plus one authorized contingency. A read-only verification pass runs while the baseline build runs in the background; its evidence feeds an issue register; fixes land as logical commits in two repos (`device/tcl/boratf`, `kernel/tcl/boratf`); the final build re-deletes stale `super.img`/`vbmeta*.img` so ninja must regenerate them.

**Tech Stack:** AOSP/LineageOS 24 build system (kati/ninja/siso), `host_init_verifier`, kernel Kconfig/defconfig, git.

**Spec:** `device/tcl/boratf/docs/superpowers/specs/2026-11-20-lineage24-issues-audit-design.md`

## Global Constraints

- **No flashing, no adb/fastboot.** The device keeps its known-good stock-vendor + GSI state. Nothing in this plan touches hardware.
- **Build budget: max 3 total** (baseline + final + 1 contingency). Each build ~40 min. Never start a second build while one runs (ninja lock).
- **Red-build policy (user decision):** fix forward, preserving uncommitted work; reverting the offending uncommitted changes back to `0c0008a` is authorized if they are the root cause. Snapshot first (Task 1) — a revert without a snapshot is forbidden.
- **Do not modify any tree file while the baseline build runs** (Task 1–2 are read-only on the tree).
- **No pushes** to any remote without explicit user request. Commits only.
- Commit message style: device repo `boratf: <lowercase summary>`; kernel repo `<file>: <action>` (matches `bora_tf_live_defconfig: enable CONFIG_…`).
- Every register row must carry an Evidence cell with a command and its actual output. Rows without evidence are the exact failure this plan exists to prevent.
- Never: add Megvii/Face++ blobs, bypass kernel module ABI checks, or commit vendor backups/signing keys/generated images.
- Scratch space: `/tmp/opencode/boratf-audit/` (create in Task 1). Build logs go to `out/` (git-ignored).

## Review Focus

1. **Baseline build red on the uncommitted state** — expected behavior is a clean `#### build completed successfully ####`; if red, Task 3 gates everything behind the red-build policy instead of proceeding as if green. *Pinned to Task 3 Step 1 (exit code + `grep '^FAILED:'`).*
2. **Edits racing the running build** — a file written mid-build can corrupt or invalidate the run. *Pinned to Task 3 Step 0: the log-completion marker must exist before the first write of Task 5; Task 2 permits reads only.*
3. **`host_init_verifier` single-file mode noise** — imports of absolute `/vendor/...` paths may error on the host even when the file is fine; conversely multi-mode with no property contexts skips property validation. *Pinned to Task 2 Step 1 (triage rule: single-mode failures are provisional) and Task 3 Step 3 (multi-mode is authoritative; pass `--property_contexts` when the file exists).*
4. **Defconfig edit silently not taking effect** — adding an option to the defconfig means nothing if the final build's `.config` doesn't show it. *Pinned to Task 8 Step 3 (grep the final `.config` for each option added in Task 6).*
5. **Mixed-generation image set surviving to flash time** — a green build with stale `super.img`/`vbmeta*.img` would still brick dm-verity later. *Pinned to Task 8 Step 2 (timestamp assertion: super/vbmeta strictly newer than system/vendor/product/odm).*
6. **Register rows without evidence** — the original audit's binder claim was wrong; a rewritten register must not repeat that. *Pinned to Task 4 Step 3 (empty-Evidence scan).*

---

### Task 1: Snapshot uncommitted work + launch baseline build

**Files:**
- Create: `/tmp/opencode/boratf-audit/` (scratch), `out/audit-baseline-build-2026-11-20.log`

**Interfaces:**
- Consumes: nothing.
- Produces: snapshot files (`uncommitted.patch`, `git-status-before.txt`, `untracked-before.txt`) that Task 3's red path and any revert depend on; a running/finished baseline build that gates Tasks 5–8.

- [ ] **Step 1: Create scratch and snapshot the uncommitted state**

```bash
mkdir -p /tmp/opencode/boratf-audit
cd /home/lucy/media/android/lineage-24/device/tcl/boratf
git diff > /tmp/opencode/boratf-audit/uncommitted.patch
git status --porcelain > /tmp/opencode/boratf-audit/git-status-before.txt
git ls-files --others --exclude-standard > /tmp/opencode/boratf-audit/untracked-before.txt
wc -l /tmp/opencode/boratf-audit/uncommitted.patch
```

Expected: non-zero line count; the three files exist. This snapshot is the only copy of today's VINTF/manifest work if a revert is ever needed.

- [ ] **Step 2: Launch the baseline build in the background**

```bash
cd /home/lucy/media/android/lineage-24
source build/envsetup.sh
lunch lineage_boratf-cp2a-userdebug
m > out/audit-baseline-build-2026-11-20.log 2>&1; echo "EXIT=$?" >> out/audit-baseline-build-2026-11-20.log
```

Run via the harness shell with `background: true` (build takes ~40 min; do not poll it — you will be notified on completion). `lunch lineage_boratf cp2a userdebug` (README form) is equivalent.

- [ ] **Step 3: Confirm the build actually started**

Run: `tail -3 /home/lucy/media/android/lineage-24/out/audit-baseline-build-2026-11-20.log`
Expected: soong/kati startup lines (not an immediate lunch error). If lunch failed, fix the lunch invocation before proceeding — everything downstream waits on this build.

---

### Task 2: Tree-source verification pass (read-only, while the build runs)

**Files:**
- Create: `/tmp/opencode/boratf-audit/evidence.md` (append-only evidence log, one section per step)
- Read-only: `device/tcl/boratf/**`, `kernel/tcl/boratf/**`, AOSP sources.

**Interfaces:**
- Consumes: running baseline build (must NOT be written to).
- Produces: `evidence.md` sections `## rc`, `## defconfig`, `## userspace-deps`, `## manifest-dup`, `## sweep` — consumed by Task 4 (register) and Task 6 (defconfig gate).

- [ ] **Step 1: Sweep every tree rc file with `host_init_verifier` (single-file mode)**

```bash
cd /home/lucy/media/android/lineage-24
for f in $(find device/tcl/boratf/rootdir -name '*.rc' | sort); do
  out/host/linux-x86/bin/host_init_verifier "$f" > /tmp/opencode/boratf-audit/rc-$(basename $f).log 2>&1 \
    && echo "PASS $f" || echo "FAIL $f"
done
```

Record every `FAIL` line plus the failing tool output in `evidence.md` under `## rc`. **Triage rule:** a failure that is only an unresolved `import /vendor/...` path is *provisional* (host cannot resolve on-device paths; Task 3 multi-mode is authoritative). A failure that is a bad `interface`/`service`/syntax line is *real* — quote it verbatim. Do not edit any rc file in this task.

- [ ] **Step 2: Defconfig vs `.config` drift for boot-relevant options**

```bash
cd /home/lucy/media/android/lineage-24
for opt in CONFIG_DEVTMPFS CONFIG_DEVTMPFS_MOUNT CONFIG_FHANDLE CONFIG_ANDROID_BINDER_IPC CONFIG_ANDROID_BINDER_DEVICES CONFIG_TMPFS CONFIG_SECURITY_SELINUX; do
  printf '%-33s defconfig=[%s] .config=[%s]\n' "$opt" \
    "$(grep -E "^#? ?$opt(=| is)" kernel/tcl/boratf/arch/arm64/configs/bora_tf_live_defconfig || echo ABSENT)" \
    "$(grep -E "^#? ?$opt(=| is)" out/target/product/boratf/obj/KERNEL_OBJ/.config || echo ABSENT)"
done | tee /tmp/opencode/boratf-audit/defconfig-drift.txt
```

Append output to `evidence.md` under `## defconfig`. Then explain any `ABSENT`-in-defconfig-but-`y`-in-`.config` row (expected candidate: binder) by reading `kernel/tcl/boratf/build.config.mtk.aarch64` and grepping for the merge step (`grep -rn 'merge_config\|android-base.config\|POST_DEFCONFIG' kernel/tcl/boratf/build.config* build/make/core/Makefile kernel/build/ 2>/dev/null | head`) — record the mechanism you find, not a guess. Note: `.config` may be regenerated mid-build; re-confirm its values in Task 3 if the build rebuilt the kernel.

- [ ] **Step 3: Evidence for the DEVTMPFS / FHANDLE claims (the audit's "boot-critical gaps")**

```bash
cd /home/lucy/media/android/lineage-24
grep -rn 'devtmpfs' system/core/ system/fs_mgr/ system/libfstab/ frameworks/native/ hardware/libhardware/ 2>/dev/null | grep -v '\.te:\|sepolicy' | tee /tmp/opencode/boratf-audit/devtmpfs-users.txt
grep -rln 'open_by_handle_at\|name_to_handle_at' system/ frameworks/base/ packages/ vendor/ 2>/dev/null | grep -v testdata | tee /tmp/opencode/boratf-audit/fhandle-users.txt
git -C kernel/tcl/boratf log --oneline -5 -- arch/arm64/configs/bora_tf_live_defconfig | tee -a /tmp/opencode/boratf-audit/fhandle-users.txt
```

Decision rule, recorded in `evidence.md` under `## userspace-deps`:
- Zero real userspace users found → mark the claim **refuted**, paste the empty/only-testdata output as evidence.
- Users found → mark **confirmed**; the affected option becomes a Task 6 fix candidate.
Also record whether this defconfig family has ever booted a released image (kernel repo `git log` / release tags) — a config that shipped and booted without the option is supporting evidence for *refuted*.

- [ ] **Step 4: Manifest duplication check (device manifest vs stock vendor fragments)**

```bash
cd /home/lucy/media/android/lineage-24
grep -oP '(?<=<name>)[^<]+' device/tcl/boratf/manifest.xml | sort -u > /tmp/opencode/boratf-audit/dev-hals.txt
grep -rhoP '(?<=<name>)[^<]+' vendor/tcl/boratf/proprietary/vendor/etc/vintf/manifest/*.xml | sort -u > /tmp/opencode/boratf-audit/stock-hals.txt
comm -12 /tmp/opencode/boratf-audit/dev-hals.txt /tmp/opencode/boratf-audit/stock-hals.txt | tee /tmp/opencode/boratf-audit/dup-hals.txt
```

Expected: empty output (no duplicated HAL names). Any line printed is a duplicate-HAL candidate → record under `## manifest-dup` in `evidence.md` with the offending name. (Green baseline later confirms `checkvintf` independently; this is the early warning.)

- [ ] **Step 5: Config sweep items**

Append to `evidence.md` under `## sweep`, each with command + actual output:

1. Partition/updater invariants: `grep -nE 'BOARD_SUPER_PARTITION_SIZE|BOARD_MAIN_SIZE|AB_OTA_UPDATER' device/tcl/boratf/BoardConfig.mk` — expect `8589934592`, `8587837440`, `false` (stock geometry, A-only).
2. Shipping-API gates: `grep -rn 'PRODUCT_PACKAGES_SHIPPING_API_LEVEL_33' build/make/ | head` — list what `PRODUCT_SHIPPING_API_LEVEL := 33` re-enables; confirm the CAS + OMX HIDL services it gates are actually installed: `grep -E 'cas@1.2|media\.omx' out/target/product/boratf/installed-files-vendor.txt`.
3. fstab review (manual read): `cat device/tcl/boratf/init/fstab.mt6765` — record: dynamic-partition entries present, `first_stage_mount` on super members, `nofail` on `oem`/`preload`, AVB/`verify` flags present, f2fs + `fileencryption` on `/data`. Flag anything contradicting this list.
4. Repo inventory: `git -C device/tcl/boratf status --porcelain` — copy into evidence; note `tools/__pycache__/` must be ignored (fix lands in Task 5, not here).
5. Kernel repo pending: `git -C kernel/tcl/boratf status --porcelain` — record (expected: 4 modified `build.config.*` files; they are prerequisites of the current build and get committed in Task 5).
6. Props sanity: `grep -E '^(ro\.|persist\.)' device/tcl/boratf/vendor.prop | head -20` and diff against `vendor/tcl/boratf/proprietary/vendor/build.prop`-style expectations only for obvious breakage (duplicates, `ro.vndk.version` present per the VNDK-31 plan) — record what you see; deep prop validation is out of scope.
7. Sepolicy neverallows and stale `PRODUCT_COPY_FILES` references are build-enforced (a violation fails the build) — no separate command here; Task 3's green/red verdict covers both. Note this explicitly in evidence so the register doesn't list them as unverified.

---

### Task 3: Baseline result gate + post-build verification

**Files:**
- Read: `out/audit-baseline-build-2026-11-20.log`, `out/target/product/boratf/` artifacts
- Append: `/tmp/opencode/boratf-audit/evidence.md` (`## baseline`, `## verifier-multi`)

**Interfaces:**
- Consumes: Task 1 build, Task 2 evidence.
- Produces: gate decision GREEN → Tasks 4–8 proceed; RED → red-build policy sub-steps first. Authoritative rc verification results for Task 4.

- [ ] **Step 0: Confirm the build finished before anything else writes to the tree**

Run: `grep -c 'build completed successfully\|EXIT=' out/audit-baseline-build-2026-11-20.log`
Expected: ≥1. Until this marker exists, no task may modify or commit tree files.

- [ ] **Step 1: Classify the build**

```bash
cd /home/lucy/media/android/lineage-24
grep 'EXIT=' out/audit-baseline-build-2026-11-20.log
grep -c '^FAILED:' out/audit-baseline-build-2026-11-20.log || true
```

GREEN = `EXIT=0` and no `FAILED:` lines. A green build also implies `checkvintf` passed (it runs as `check_vintf_all` inside the build); confirm by `grep -c 'checkvintf\|check_vintf' out/audit-baseline-build-2026-11-20.log` — record the count so the register can cite it. **If RED:** capture the failure with `grep -B5 -A30 '^FAILED:' out/audit-baseline-build-2026-11-20.log | head -150 > /tmp/opencode/boratf-audit/baseline-failure.txt`, record it as issue **B-01** (blocker) in evidence, then apply the red-build policy *within this task*:
- Trace root cause to a file in the snapshot (`git -C device/tcl/boratf diff` vs `/tmp/opencode/boratf-audit/uncommitted.patch`).
- If today's uncommitted changes are the cause: fix forward is preferred; reverting only the offending files to `0c0008a` is authorized (`git -C device/tcl/boratf checkout 0c0008a -- <file>`) because the snapshot exists.
- If the cause is elsewhere: fix forward (e.g. BoardConfig/device.mk), one coherent change at a time.
- Re-run the build (this consumes the contingency build only if the *final* build already happened; a red baseline rebuild is still inside the 2-planned budget — count carefully and record `builds-used` in evidence).

- [ ] **Step 2: Authoritative rc verification (multi-partition mode)**

```bash
cd /home/lucy/media/android/lineage-24
PC=""
[ -f out/target/product/boratf/vendor/etc/selinux/vendor_property_contexts ] && PC="--property_contexts=out/target/product/boratf/vendor/etc/selinux/vendor_property_contexts"
out/host/linux-x86/bin/host_init_verifier \
  --out_system=out/target/product/boratf/system \
  --out_vendor=out/target/product/boratf/vendor \
  --out_product=out/target/product/boratf/product \
  --out_odm=out/target/product/boratf/odm $PC
echo "EXIT=$?"
```

Expected: `EXIT=0`, no `error` lines. Append full output to `evidence.md` under `## verifier-multi`. Any real failure here is a register issue (severity *major*) with the exact error quoted; classify Task 2's provisional single-mode failures against this result (provisional failure that multi-mode passes → **refuted**, note it).

- [ ] **Step 3: Post-build `.config` re-confirmation and artifact timestamps**

```bash
cd /home/lucy/media/android/lineage-24
for opt in CONFIG_DEVTMPFS CONFIG_FHANDLE CONFIG_ANDROID_BINDER_IPC; do grep -E "^#? ?$opt(=| is)" out/target/product/boratf/obj/KERNEL_OBJ/.config; done
stat -c '%y %n' out/target/product/boratf/{super.img,system.img,vendor.img,product.img,odm.img,boot.img,vbmeta.img,vbmeta_system.img,vbmeta_vendor.img}
```

Record both blocks in `evidence.md`. Note which images (if any) the baseline already regenerated vs which stay stale — this calibrates Task 8's delete-list. Also record `builds-used` count so far.

---

### Task 4: Write the issue register

**Files:**
- Modify: `device/tcl/boratf/bootability_audit.md` (full restructure)

**Interfaces:**
- Consumes: all of `/tmp/opencode/boratf-audit/evidence.md`.
- Produces: the register table (IDs B-01…) consumed by Tasks 5–8 to fill in statuses.

- [ ] **Step 1: Restructure the document**

Replace the body of `bootability_audit.md` with: a short header (date, target `lineage_boratf-cp2a-userdebug`, links to the design doc), then the register table, then the existing sections 2–8 kept verbatim as "Reference material" (boot layout, HAL manifest summary, init notes, known limitations). Table schema exactly:

```
| ID | Severity | Issue | Evidence | Fix | Status |
```

- [ ] **Step 2: Seed the register from evidence**

Minimum rows (fill Evidence from `evidence.md`, never from memory):

- **B-01** blocker — baseline build result (green proves coherence; red = the captured failure + its fix).
- **B-02** major — `m otapackage` target unavailable (`build_ota_package := false` guard, `build/make/core/Makefile:5862-5894`) → Fix: README note (Task 7).
- **B-03** major — stale `super.img`/`vbmeta*.img` vs newer partition images → Fix: delete + rebuild (Task 8).
- **B-04** minor — audit's binder claim wrong (`.config` has `CONFIG_ANDROID_BINDER_IPC=y`) → Status: **refuted**, cite Task 2 Step 2 output.
- **B-05** minor — DEVTMPFS claim → Status per Task 2 Step 3 decision rule.
- **B-06** minor — FHANDLE claim → Status per Task 2 Step 3 decision rule.
- **B-07** major — uncommitted work across 13 modified + 5 untracked files → Fix: Task 5 commits.
- **B-08…** — every rc failure, manifest duplicate, sweep contradiction, and any new finding from Tasks 2–3. Severity: *blocker* prevents build/boot, *major* degrades function, *minor* hygiene.

- [ ] **Step 3: Empty-Evidence scan (the gate against repeating the binder mistake)**

```bash
grep -n '^| B-' device/tcl/boratf/bootability_audit.md | grep -vE '\|[^|]*`[^`]+`[^|]*\|' || true
```

Expected: no output. Manually eyeball every row: Evidence must contain a command or file:line citation with its actual result. Fix any row that doesn't.

---

### Task 5: Commit pending work (gated on GREEN baseline)

**Files:**
- Create: `device/tcl/boratf/.gitignore` (contents: `__pycache__/` and `*.pyc`)
- Commit: all files from `/tmp/opencode/boratf-audit/git-status-before.txt` + `untracked-before.txt`, minus `__pycache__`.

**Interfaces:**
- Consumes: Task 3 GREEN gate (if RED, Task 3's policy ran first; commit whatever state is now green).
- Produces: clean `git status` in both repos; register rows B-01/B-07 → *fixed*.

- [ ] **Step 1: Verify the gate still holds**

Run: `grep 'EXIT=0' out/audit-baseline-build-2026-11-20.log` — if not present, STOP; resolve Task 3 first.

- [ ] **Step 2: Add `.gitignore` and stage in logical groups**

```bash
cd /home/lucy/media/android/lineage-24/device/tcl/boratf
printf '__pycache__/\n*.pyc\n' > .gitignore
```

Commit groups (device repo, one `git add <paths> && git commit -m …` per group; use `git add -p device.mk` only if a clean hunk split is obvious — otherwise put the whole file in group 2 and note it):

| # | Message | Paths |
|---|---------|-------|
| G1 | `boratf: regenerate VINTF manifest and compatibility matrices` | `manifest.xml`, `vintf/` |
| G2 | `boratf: shipping API 33 gates, vndservices and cp2a lunch choices` | `device.mk`, `AndroidProducts.mk`, `BoardConfig.mk`, `lineage.dependencies` |
| G3 | `boratf: fstab and rootdir rc updates` | `init/fstab.mt6765`, `rootdir/` |
| G4 | `boratf: proprietary file lists and extraction tooling` | `proprietary-files*.txt`, `tools/`, `vendor.prop`, `.gitignore` |
| G5 | `boratf: add design docs and issue register` | `bootability_audit.md`, `docs/superpowers/` |

- [ ] **Step 3: Commit the kernel repo's pending build.config fixes**

```bash
cd /home/lucy/media/android/lineage-24/kernel/tcl/boratf
git add build.config.mtk.aarch64 build.config.mtk.aarch64.kasan build.config.mtk.aarch64.ubsan build.config.mtk.arm
git commit -m "build.config.mtk: switch to clang-r416183b"
```

- [ ] **Step 4: Verify both repos are clean**

Run: `git -C device/tcl/boratf status --porcelain; git -C kernel/tcl/boratf status --porcelain`
Expected: no output (except anything created after the snapshot, which must be triaged explicitly). `git -C device/tcl/boratf log --oneline -6` shows G1–G5.

---

### Task 6: Kernel defconfig fixes (gated on Task 2 Step 3 evidence)

**Files:**
- Modify: `kernel/tcl/boratf/arch/arm64/configs/bora_tf_live_defconfig` (only if evidence says confirmed)

**Interfaces:**
- Consumes: `## userspace-deps` decision (confirmed/refuted per option).
- Produces: defconfig lines that Task 8 Step 3 must find as `=y` in the final `.config`.

- [ ] **Step 1: Apply only confirmed options**

For each option Task 2 Step 3 marked **confirmed**, append its `CONFIG_…=y` line to `bora_tf_live_defconfig` in the appropriate existing section (match surrounding comment style). If both DEVTMPFS and FHANDLE are **refuted**: make no change, and ensure the register rows say *refuted* with evidence — do not "fix" a refuted claim.

- [ ] **Step 2: Commit (kernel repo)**

```bash
cd /home/lucy/media/android/lineage-24/kernel/tcl/boratf
git add arch/arm64/configs/bora_tf_live_defconfig
git commit -m "bora_tf_live_defconfig: enable CONFIG_<OPTION>"
```
One commit per option (matches existing history style). If no options confirmed, skip this step and record "no change — claims refuted" in evidence.

---

### Task 7: README documentation fixes

**Files:**
- Modify: `device/tcl/boratf/README.md` — Building section and Flashing section.

**Interfaces:**
- Consumes: register rows B-02, B-03.
- Produces: documented mechanism; register B-02 → *fixed*.

- [ ] **Step 1: Add the otapackage note to Building**

After the `m` snippet, add a short note: `m otapackage` is unavailable on this tree because `PRODUCT_BUILD_RECOVERY_IMAGE := false` leaves `recovery_fstab` empty, so `build/make/core/Makefile` sets `build_ota_package := false` and the target is never defined — use plain `m` (this is a one-off build; OTA packaging is intentionally out of scope).

- [ ] **Step 2: Add the stale-image caveat to Flashing**

Add one line: before flashing, verify `super.img` and `vbmeta*.img` are newer than `system.img`/`vendor.img`/`product.img`/`odm.img` in `out/target/product/boratf/` — ninja skips relinking unchanged outputs, so a stale `super.img` mixes generations and stale vbmeta descriptors break dm-verity.

- [ ] **Step 3: Commit**

```bash
cd /home/lucy/media/android/lineage-24/device/tcl/boratf
git add README.md && git commit -m "boratf: document otapackage unavailability and stale image caveat"
```

---

### Task 8: Final verification build

**Files:**
- Delete: `out/target/product/boratf/{super.img,vbmeta.img,vbmeta_system.img,vbmeta_vendor.img}`
- Create: `out/audit-final-build-2026-11-20.log`
- Modify: `device/tcl/boratf/bootability_audit.md` (statuses → *verified*)

**Interfaces:**
- Consumes: Tasks 5–7 complete (both repos committed).
- Produces: final green build; register statuses verified; last commit.

- [ ] **Step 1: Delete stale outputs, launch final build**

```bash
cd /home/lucy/media/android/lineage-24
rm -f out/target/product/boratf/{super.img,vbmeta.img,vbmeta_system.img,vbmeta_vendor.img}
source build/envsetup.sh && lunch lineage_boratf-cp2a-userdebug
m > out/audit-final-build-2026-11-20.log 2>&1; echo "EXIT=$?" >> out/audit-final-build-2026-11-20.log
```

Background execution, same as Task 1. If `builds-used` would exceed 3, stop and report to the user instead of building.

- [ ] **Step 2: Assert green + artifact consistency**

```bash
cd /home/lucy/media/android/lineage-24
grep 'EXIT=0' out/audit-final-build-2026-11-20.log || { echo RED; grep -B5 -A30 '^FAILED:' out/audit-final-build-2026-11-20.log | head -150; }
python3 - <<'EOF'
import os, datetime
p='out/target/product/boratf'
inputs=['system.img','vendor.img','product.img','odm.img','boot.img']
outputs=['super.img','vbmeta.img','vbmeta_system.img','vbmeta_vendor.img']
newest_in=max(os.path.getmtime(f'{p}/{i}') for i in inputs)
for o in outputs:
    t=os.path.getmtime(f'{p}/{o}')
    print(o, 'OK' if t>newest_in else 'STALE')
    assert t>newest_in, o+' is stale'
EOF
```

Expected: `EXIT=0`, every output `OK`. If RED → Task 9. If any `STALE` → delete that file, rebuild (counts toward budget), re-assert.

- [ ] **Step 3: Verify defconfig changes took effect + re-run verifier**

```bash
cd /home/lucy/media/android/lineage-24
# for each option added in Task 6 (skip if none):
grep -E '^CONFIG_(DEVTMPFS|FHANDLE)=y' out/target/product/boratf/obj/KERNEL_OBJ/.config
out/host/linux-x86/bin/host_init_verifier --out_system=out/target/product/boratf/system --out_vendor=out/target/product/boratf/vendor --out_product=out/target/product/boratf/product --out_odm=out/target/product/boratf/odm; echo "EXIT=$?"
```

Expected: every Task 6 option present as `=y`; verifier `EXIT=0`. A missing option means the defconfig edit didn't take — investigate (wrong defconfig, stale kernel obj) before declaring done.

- [ ] **Step 4: Flip register statuses and commit**

Update `bootability_audit.md`: B-02, B-03, B-07 → *verified* (cite final log/timestamps); B-05/B-06 stay *refuted* unless evidence said otherwise; append a final build summary line (log path, builds-used, image timestamps).

```bash
cd /home/lucy/media/android/lineage-24/device/tcl/boratf
git add bootability_audit.md && git commit -m "boratf: mark audit issues verified after final build"
```

---

### Task 9: Contingency (only if Task 8 Step 2 is RED)

**Files:** as required by the failure.

- [ ] **Step 1: Triage** — capture `baseline-failure`-style excerpt to `/tmp/opencode/boratf-audit/final-failure.txt`; classify against recent commits (Task 5–7 changes are prime suspects; snapshot/revert rules from Global Constraints still apply to any pre-Task-5 work, but committed work is fixed forward by reverting the *commit* if needed: `git revert <sha>`).
- [ ] **Step 2: Fix + rebuild** — one coherent fix, then re-run Task 8 Steps 1–3. This is the third and final build; if it is still red, stop, update the register with the open blocker, commit, and report to the user — do not exceed 3 builds.
- [ ] **Step 3: Complete Task 8 Step 4** after green.

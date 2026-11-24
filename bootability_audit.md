# Bootability Audit for TCL boratf (MT6765) — LineageOS 24 / Android 17

**Date**: 2026-11-20 (register written 2026-11-23, Task 4 of the audit plan)
**Target**: `lineage_boratf-cp2a-userdebug`
**ROM**: LineageOS 24 (Android 17), TCL Ion V T607DL (`boratf`)
**Plan**: `docs/superpowers/plans/2026-11-20-lineage24-issues-audit.md` · **Evidence log**: `/tmp/opencode/boratf-audit/evidence.md`

**Final build**: 2026-11-23 — `out/audit-final-build-2026-11-23.log` → `build completed successfully (01:15:06)`, `EXIT=0`, 0 `FAILED:` (builds-used: **3/3**, all green); images rebuilt 20:46–21:05 (`super.img` 21:05:24 newest); `avbtool verify_image --follow_chain_partitions` EXIT=0; multi-mode `host_init_verifier` EXIT=0.

Every Evidence cell cites a command from the evidence log with its actual output. Severity: *blocker* prevents build/boot, *major* degrades function, *minor* hygiene.

## Issue register

| ID | Severity | Issue | Evidence | Fix | Status |
|----|----------|-------|----------|-----|--------|
| B-01 | blocker | Baseline build RED: `checkvintf` `Conflicting FqInstance` — device manifest re-declared HIDL `gnss@2.1::IGnss/default` and `wifi@1.5::IWifi/default` also shipped by stock vintf fragments (`gnss@2.1-service.xml`, `android.hardware.wifi@1.0-service.xml`); root cause = today's uncommitted manifest rewrite (66+/275−) | `grep 'EXIT=' out/audit-baseline-build-2026-11-20.log` → `EXIT=1`; `grep -c '^FAILED:' …` → `2` (1 real); verbatim failure in `/tmp/opencode/boratf-audit/baseline-failure.txt`: `Cannot add manifest fragment /vendor/etc/vintf/manifest/gnss@2.1-service.xml: HAL "android.hardware.gnss" has a conflict: Conflicting FqInstance: @2.1::IGnss/default`; sandbox enumeration `checkvintf-enum.txt` → exactly 2 conflicts (try3 EXIT=0 CLEAN) | Fix-forward: removed the two HIDL `<hal>` blocks from `device/tcl/boratf/manifest.xml`, replaced with comments citing the owning stock fragments (same pattern as the pre-existing DRM comment); snapshot of pre-fix state at `/tmp/opencode/boratf-audit/uncommitted.patch` | **fixed** — sandbox `checkvintf --check-one` EXIT=0 pre-verified; build #2 GREEN: `tail out/audit-rebuild1-2026-11-23.log` → `build completed successfully (01:40:08)`, `EXIT=0`, `grep -c '^FAILED:'` → `0` |
| B-02 | major | `m otapackage` target unavailable by design: `PRODUCT_BUILD_RECOVERY_IMAGE := false` → no `recovery_fstab` → `build_ota_package := false` guard fires | `grep -n 'PRODUCT_BUILD_RECOVERY_IMAGE' device/tcl/boratf/device.mk` → `device/tcl/boratf/device.mk:116:PRODUCT_BUILD_RECOVERY_IMAGE := false`; `grep -n 'build_ota_package := false' build/make/core/Makefile` → lines 5862, 5868, 5871, 5874, 5885, 5889, 5894; guard at 5889–5894: `ifeq ($(recovery_fstab),) … build_ota_package := false` (no recovery.fstab exists: `grep -rn 'recovery.fstab' device/tcl/boratf/BoardConfig.mk device.mk` → no output) | README note documenting why OTA packaging is unavailable and what to use instead (Task 7) | **verified** — README.md Building section documents the `recovery_fstab` → `build_ota_package := false` chain (commit `bfffe55`); final build #3 green confirms no target regression |
| B-03 | major | Stale `super.img`/`vbmeta*.img` risk: artifacts older than freshly-rebuilt partition images would ship a mixed super | Task 3 Step 3b `stat -c '%y %n' out/target/product/boratf/{super.img,…}` → **all 9 images regenerated 2026-11-23** (odm 17:38, product 17:41, boot 18:03, vendor 18:06, vbmeta_vendor 18:06, system 18:07, vbmeta 18:09, vbmeta_system 18:09, super 18:09); no stale Nov-15 artifacts remain after build #2 | Delete stale images so ninja regenerates them, then rebuild (Task 8) | **verified** — Task 8 deleted `super.img`/`vbmeta*.img` before build #3; rebuilt 2026-11-23 21:05:03–21:05:24, all newer than their real inputs; `avbtool verify_image --follow_chain_partitions` → EXIT=0 (boot/system/vendor/odm/product/dtbo descriptors all match image bytes) |
| B-04 | minor | Original audit claimed `CONFIG_ANDROID_BINDER_IPC`/`BINDER_DEVICES` missing ("will break servicemanager") — **wrong** | `grep -E '^#? ?CONFIG_ANDROID_BINDER_IPC(=| is)' out/target/product/boratf/obj/KERNEL_OBJ/.config` → `CONFIG_ANDROID_BINDER_IPC=y`; mechanism: defconfig line 2 `CONFIG_ANDROID_DEFAULT_SETTING=y` → `drivers/misc/mediatek/Kconfig.default:8` `select ANDROID_BINDER_IPC` (also `select SECURITY_SELINUX` line 254, `select TMPFS` line 507); android-base.config merge candidate refuted (`grep 'android-base' vendor/lineage/build/tasks/kernel.mk` → no hits; build log shows only `scripts/kconfig/conf --olddefconfig Kconfig`) | none — claim corrected in this register (reference §3 kept verbatim per plan, superseded by this row) | **refuted** |
| B-05 | minor | Original audit claimed missing `CONFIG_DEVTMPFS` is boot-critical ("/dev nodes may not appear") | plan Step 3 command `grep -rn 'devtmpfs' system/core/ system/fs_mgr/ system/libfstab/ frameworks/native/ hardware/libhardware/ \| grep -v '\.te:\|sepolicy'` → `--- devtmpfs hits: 0 ---` (shell `sh_20ab7edd9001`); corroborated: `grep 'devtmpfs' system/core --include='*.{cpp,c,h,rc,mk,bp,sh}'` → `No matches found`; `grep -rn 'select DEVTMPFS' kernel/tcl/boratf/ --include='Kconfig*'` → no hits; `.config` → `# CONFIG_DEVTMPFS is not set`; release tag `v19.1` (2026-11-10) defconfig shipped without it | none — claim corrected in this register; Android init populates /dev via tmpfs + ueventd, not devtmpfs | **refuted** (zero real userspace users; shipped config proves it boots without it) |
| B-06 | minor | Original audit claimed `CONFIG_FHANDLE` unset "may affect file handle management" | plan-exact grep `grep -rln 'open_by_handle_at\|name_to_handle_at' system/ frameworks/base/ packages/ vendor/ \| grep -v testdata` → 8 hits, **zero source files**: 2× Virtualization `cidata.iso` disk images + 6× **guest-kernel** `System.map` symbol tables (android15-6.6/6.12 syscall symbols, not callers; `grep -E '\.(c\|cc\|cpp\|h\|java…)$' fhandle-users.txt` → none); `system/vold` → `No matches found`; both defconfig and `.config` → `# CONFIG_FHANDLE is not set`; AOSP `kernel/configs/android-base.config:4` also not set; `git log -S 'CONFIG_FHANDLE=y' -- …bora_tf_live_defconfig` → never; release tag `v19.1` shipped without it | none — claim corrected in this register | **refuted** (zero real userspace users) |
| B-07 | major | Uncommitted work: 13 modified + 8 untracked files in device repo, 4 modified in kernel repo — the build's provenance is unreproducible and includes the B-01 root cause | `git -C device/tcl/boratf status --porcelain` → 13 `M` + 8 `??` (incl. `?? tools/__pycache__/`); `git -C kernel/tcl/boratf status --porcelain` → 4 `M build.config.*` (clang-r416183b switch); snapshots `/tmp/opencode/boratf-audit/{git-status-before,untracked-before}.txt` | Commit in logical groups G1–G5 + kernel build.configs; add `.gitignore` for `__pycache__/` (Task 5) | **verified** — device repo G1–G5 (`cdd52df..2e6cbcb`), kernel `32c23b93b build.config.mtk: switch to clang-r416183b`; both `git status --porcelain` → empty; build #3 ran from this committed state |
| B-08 | blocker | Uncommitted manifest rewrite silently dropped **24 HALs** present at `0c0008a` (entire radio/RIL chain, `composer_ext`, Trustonic TUI, keymaster_attestation, tetheroffload, …); no shipped vintf fragment declares any of them → their stock services would fail `hwservicemanager` registration at boot (VINTF enforcement) | `hal_diff.py` + `comm -23 head-hals.txt work-hals.txt` → 24 names (list in evidence §manifest-drop-audit); coverage loop vs `out/…/vendor/etc/vintf/manifest/` → **all 24 UNCOVERED**; composer_ext proof: `git show HEAD:manifest.xml \| grep -A7 composer_ext` → block present, `grep -c composer_ext manifest.xml` → `0`, `grep -rl composer_ext out/…/vendor/etc/vintf/` → none, while `vendor/…/lib64/hw/hwcomposer.mt6765.so` + `composer_ext@1.0.so` ship; version-level loss: audio 7.1 | Ran `/tmp/opencode/boratf-audit/restore_hal.py`: restored the 24 `<hal>` blocks verbatim from `0c0008a` + audio `<version>7.1</version>`; gnss/wifi intentionally NOT restored (stock fragments own them) | **fixed** — `minidom` XML-OK; `hal_diff.py` → no missing HALs, 5 valid additions intact; sandbox `checkvintf --check-one` with restored manifest + all fragments → `Successfully processed VINTF information` ×2, `EXIT=0`; **confirmed in-tree by build #3**: green `EXIT=0` with `checkvintf` ran ×2 (`out/audit-final-build-2026-11-23.log`) |
| B-09 | minor | Stale non-shipping rc file `rootdir/vendor/etc/init/android.hardware.graphics.composer@2.1-service.rc` has an invalid `interface vendor.mediatek.hardware.composer_ext@1.0::IComposerExt` line (not built as a `hidl_interface` target) | rc sweep: `host_init_verifier <file>` → `invalid interface in service 'vendor.hwcomposer-2-1': … 'vendor.mediatek.hardware.composer_ext@1.0::IComposerExt'. Please ensure the interface is spelled correctly…` (`rc-sweep.txt` FAIL 1); **provenance**: `grep -rln 'service vendor.hwcomposer-2-1' device/ hardware/ vendor/` → only the tree's rootdir copy + `hardware/interfaces/graphics/composer/2.1/default/android.hardware.graphics.composer@2.1-service.rc`; installs file: `out/soong/installs-lineage_boratf.mk:611256: …vendor/etc/init/…rc: hardware/interfaces/graphics/composer/2.1/default/…rc` → the SHIPPED rc is AOSP's (single valid `composer@2.1::IComposer` line, 330 bytes in `installed-files-vendor.txt:2020`); stock blob rc absent (`stat vendor/tcl/boratf/proprietary/…rc` → "stock rc absent"); multi-mode verifier over all of `out/` → `VERIFIER-EXIT=0` | delete or correct the stale tree copy when `rootdir/` is committed (Task 5/G3) | **fixed** — deleted in `697e3f9 boratf: drop stale non-shipping init rc copies` (provenance proves nothing ships it; no imports/copies reference it) |
| B-10 | minor | Stale non-shipping rc file `rootdir/vendor/etc/init/android.hardware.memtrack@1.0-service.rc` references `android.hardware.memtrack@1.0::IMemtrack`, an interface this tree doesn't ship | rc sweep FAIL 2 verbatim: `invalid interface … 'android.hardware.memtrack@1.0::IMemtrack'`; `ls -d hardware/interfaces/memtrack/1.0` → absent (only `OWNERS`, `aidl`); **not installed**: `ls out/…/vendor/etc/init/ \| grep memtrack` → only `memtrack-mediatek.rc` (which starts `/vendor/bin/hw/android.hardware.memtrack-service.mediatek`, AIDL); multi-mode verifier → EXIT=0 | delete the stale tree copy when `rootdir/` is committed (Task 5/G3) | **fixed** — deleted in `697e3f9 boratf: drop stale non-shipping init rc copies` |
| B-11 | minor | rc sweep FAIL: `rootdir/vendor/etc/ueventd.rc` "Invalid section keyword found" | verbatim: `host_init_verifier: …/ueventd.rc: 2: Invalid section keyword found`; file content is ueventd device-permission lines (`/dev/block/mmcblk0 0660 root system`), i.e. ueventd-format parsed as init by single-file mode; multi-mode verifier (authoritative, doesn't parse it as init) → `VERIFIER-EXIT=0` | none | **refuted** (tool mismatch) |
| B-12 | minor | Manifest duplicate-HAL scan found 3 name collisions between device manifest and stock fragments | `comm -12 dev-hals.txt stock-hals.txt` → `android.hardware.graphics.composer` (stock `manifest_hwcomposer.xml` carries `override="true"` — verified `grep -o 'override="true"' …` → match; intentional), `android.hardware.gnss` HIDL (true conflict → B-01), `android.hardware.wifi` HIDL 1.5 (true conflict → B-01) | gnss/wifi resolved in B-01; composer override is by-design | **resolved** (B-01) / composer refuted as intentional |
| B-13 | minor | fstab review contradicted the plan's expectations: no `oem`/`preload` entries at all, and no `verify`/`avb` fs_mgr flags anywhere | `grep -nE 'oem\|preload' device/tcl/boratf/init/fstab.mt6765` → no matches; `grep -nE 'verify\|avb' …` → no matches; AVB relies on the bootloader/vbmeta chain (`vbmeta_vendor`/`vbmeta_system` first_stage,nofail entries, lines 29–32); reference §6 still claims "fstab marks `oem`/`preload` as `nofail`" — stale | record factually; no change (device has no such mount points; stock fstab agrees) | open (accepted — informational) |
| B-14 | minor | `PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := false` disables OTA-time kernel requirement enforcement | `grep -rn 'PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS' device/tcl/boratf/` → `device.mk:415` (and README.md:105 documents it as a one-off) | none — documented one-off, README note covers it (Task 7) | open (accepted, documented) |
| B-15 | minor | `rootdir/Android.bp` defines `init.mt6762.rc.symlink` / `fstab.mt6762.symlink` — mt6762 (wrong SoC name for mt6765 device?) | `grep -n 'name:' device/tcl/boratf/rootdir/Android.bp` → `init.mt6762.rc.symlink`, `fstab.mt6762.symlink`; consumers found: `grep -rn 'mt6762.symlink' device/` → `device.mk:76` (`vendor/etc/fstab.mt6762 is provided by the fstab.mt6762.symlink module`), `device.mk:403-404` (both in `PRODUCT_PACKAGES`); module body: `installed_location: "etc/init/hw/init.mt6762.rc", symlink_target: "init.mt6765.rc"` — stock vendor reads the mt6762-named paths, symlinks bridge to the mt6765 files | none — by design (stock path compatibility) | **refuted** |
| B-16 | minor | Sepolicy neverallows + stale `PRODUCT_COPY_FILES` are build-enforced (cannot be pre-audited statically) | plan Step 7: no separate command; evidence: baseline kati stage green (`[100% 39/39] writing make module actions`, no kati errors) and build #2 GREEN (`grep -c '^FAILED:'` → 0) covers both | none | **verified by build #2** (build-enforced, green) |
| B-17 | minor | Props sanity, partition invariants, shipping-API gates, kernel repo pending files — sweep items with no defects found | `grep -oP '^[^=\s]+' vendor.prop \| sort \| uniq -d` → empty (no dup keys); `grep -n 'AB_OTA_UPDATER' BoardConfig.mk` → `false`, `BOARD_SUPER_PARTITION_SIZE` → `8589934592`, `BOARD_MAIN_SIZE` → `8587837440`; CAS+OMX gated services present in `installed-files-vendor.txt` (`android.hardware.cas@1.2-service`, `media.omx@1.0-service`); `ro.vndk.version=31` at `vendor.prop:250` | none | **verified** (no defect) |

---

## Reference material

The sections below are the original audit (2026-11-20), kept verbatim per plan Task 4 Step 1. Where they conflict with the register above (notably §3's kernel-config claims and §6's fstab claim), **the register is authoritative**.

### 1. Build Status & Recent Fixes

| Issue | Fix | Status |
|-------|-----|--------|
| `ccache: Could not find compiler "clang" in PATH` | Created symlinks `clang-r416183b` and `clang-r383902` → `../../kernel/linux-x86/clang-r416183b`; `prebuilts-master` → `prebuilts` in `prebuilts/clang/host/linux-x86/` | Completed |
| `unknown assembler invoked` | Updated `LD_LIBRARY_PATH` / `CLANG_PREBUILT_BIN` from `clang-r383902` to `clang-r416183b` in `build.config.mtk.aarch64`, `.kasan`, `.ubsan`, `build.config.mtk.arm` | Completed |
| `checkMatrixHalsHasDefinition` VINTF build error | Removed 5 HAL entries from FCM compatibility matrices (android.hardware.automotive.sv, android.hardware.dumpstate, android.hardware.input.classifier, android.hardware.ir) and optional android.hardware.memtrack from level-5 matrix | Completed |
| `manifest_media_c2_V1_2_default.xml` duplicate-HAL conflict | **Removed** `<hal format="hidl"><name>android.hardware.media.c2</name>...</hal>` block from `device/tcl/boratf/manifest.xml` (lines 120–128). The stock vendor fragment (`manifest_media_c2_V1_2_default.xml`) already provides the `android.hardware.media.c2 @1.2::IComponentStore/default` declaration via shipped blobs. | Completed |
| DRM duplicate manifest | **Removed** `<hal format="hidl"><name>android.hardware.drm</name>...</hal>` block from `device/tcl/boratf/manifest.xml` (lines 44–57). The stock vendor fragment (`manifest_android.hardware.drm@1.4-service.widevine.xml`) already provides the declaration. | Completed |

| Parameter | Value |
|-----------|-------|
| `BOARD_BOOTIMAGE_PARTITION_SIZE` | 0x4007800 (67108864 bytes ≈ 64 MiB) |
| `BOARD_KERNEL_PARTITION_SIZE` | Not specified in BoardConfig.mk (uses default) |
| `BOARD_RECOVERYIMAGE_PARTITION_SIZE` | Not specified (recovery not built: `PRODUCT_BUILD_RECOVERY_IMAGE := false`) |
| `BOARD_PAGE_SIZE` | 2048 |
| `BOARD_HEADER_VERSION` | 2 |
| `BOARD_KERNEL_BASE` | 0x40078000 |
| `BOARD_TAGS_OFFSET` | 0x07800000 |
| `BOARD_RAMDISK_OFFSET` | 0x0F000000 |
| `BOARD_SECOND_OFFSET` | 0x00000000 |
| `BOARD_DTB_OFFSET` | 0x0F000000 |
| `BOARD_KERNEL_SECTION` | `zImage` (prebuilt) |
| `BOARD_MKBOOTIMG_ARGS` | `--base 0x40078000 --pagesize 2048 --board <empty> --kernel_offset 0x00008000 --ramdisk_offset 0x0F000000 --tags_offset 0x07800000 --dt_offset 0x0F000000` |

**Note**: `out/target/product/boratf/boot.img` exists at exactly 64.0 MiB, matching `BOARD_BOOTIMAGE_PARTITION_SIZE`.

### 2. Kernel Config Gaps (boot-critical, not yet fixed) — **superseded by register B-04/B-05/B-06**

| Missing config | Impact |
|----------------|--------|
| `CONFIG_DEVTMPFS` | Required for automatic device node population; without it, `/dev` nodes may not appear, causing early init failures. |
| `CONFIG_ANDROID_BINDER*`, `CONFIG_ANDROID_BINDER_DEVICES` | Binder IPC is fundamental to Android; missing these will break `servicemanager`, `processes`, and cross-process communication. |
| `CONFIG_FHANDLE` | Not set; may affect file handle management in certain contexts. |

These gaps are tracked in `kernel/tcl/boratf/arch/arm64/configs/bora_tf_live_defconfig`.

### 3. VNDK / APEX

| Setting | Value / Comment |
|---------|-----------------|
| `PRODUCT_EXTRA_VNDK_VERSIONS := 31` | Enables `com.android.vndk.v31` apex; VNDK 31 libraries map from `/apex/` into vendor. |
| `BOARD_VNDK_VERSION := 31` | In `BoardConfig.mk`; tells the build to treat the stock-blob vendor as VNDK 31. |
| `TARGET_KERNEL_CLANG_VERSION := r416183b` | Device-level clang override; global `LLVM_AOSP_PREBUILTS_VERSION` not defined in this tree. |
| Stock vendor carries **no** VNDK libraries of its own (`libbase`, `libutils`, `libcutils`, `liblog`, `libc++`, `libhidlbase`, `binder`, `processgroup` absent from `/vendor/lib64`). These must come from the system apex. |

### 4. HAL Manifest Summary (post-fix) — **superseded by register B-01/B-08**

Key HALs declared in `device/tcl/boratf/manifest.xml` (remaining entries):

- `android.hardware.audio @7.0::IDevicesFactory/default`
- `android.hardware.audio.effect @7.0::IEffectsFactory/default`
- `android.hardware.bluetooth @1.1::IBluetoothHci/default`
- `android.hardware.camera.provider @2.6::ICameraProvider/internal/0`
- `android.hardware.drm` — **omitted from device manifest** (covered by stock vendor fragment)
- `android.hardware.gatekeeper @1.0`
- `android.hardware.keymaster @4.1`
- `android.hardware.gnss @2.1`
- `android.hardware.memtrack` — **optional, level-5 matrix only**
- `vendor.mediatek.hardware.mtkpower @1.2::IMtkPower/default`
- `vendor.mediatek.hardware.nvram @1.1::INvram/default`
- `vendor.mediatek.hardware.pq @2.15::IPictureQuality/default`
- `android.hardware.media.omx @1.0` — **kept** (no duplicate vendor fragment; safe to declare)
- `android.hardware.memtrack` — already removed from level-5
- Various Mediatek-specific HIDL HALs

HALs **omitted** from device manifest (covered by stock vendor fragments):
- `android.hardware.drm` — vendor fragment handles it
- `android.hardware.media.c2` — vendor fragment handles it

HALs excluded per LineageOS policy:
- `libMegfaceUnlock.so`, `libmegface.so`, `megvii_model_file` — **prohibited** (Face++/Megvii blobs not shipped)

### 5. Init / RAMDISK — **fstab claim superseded by register B-13**

- 8 init rc files imported from `rootdir/vendor/etc/init/hw/init.mt6765.rc`:
  - `atcid.rc`, `dmc_core.rc`, `em_hidl_use` (had `host_init_verifier` failures in Phase 4; fixed by commenting out `interface` lines)
  - Plus: `cpu@1.0`, `ddr_viper@1.0`, `gpu@1.0`, `mt6765-ufs`, `perf@1.0`, `pmic@1.0`, `wmt@1.0`
- fstab: dynamic-partition `first_stage_mount` entries with f2fs userdata and inlinecrypt
- SEpolicy: minimal; fstab marks `oem`/`preload` as `nofail`

### 6. Known Limitations (from `README.md`)

- Stock TCL UHBG vendor carries **no VNDK libraries of its own** — VNDK 31 apex must be shipped from system.
- Wi-Fi/BT stock modules require donor kernel CRC matching; **do not bypass kernel module ABI checks**.
- Recovery image **not built** (`PRODUCT_BUILD_RECOVERY_IMAGE := false`); TWRP is a separate tree.
- `libMegviiUnlock.so` (hw/tctface.default.so dependency) is prohibited — not included.
- `PRODUCT_OTA_ENFORCE_VINTF_KERNEL_REQUIREMENTS := false` (kernel requirements enforcement disabled).
- No `system_ext` partition (fused into `system`).

### 7. Next Steps After Build Completes — **superseded by the audit plan**

1. If the build finishes past the VINTF step, proceed to `make -j` and flash testing.
2. Fix kernel defconfig gaps: add `CONFIG_DEVTMPFS`, `CONFIG_ANDROID_BINDER_DEVICES`, and `CONFIG_FHANDLE`.
3. Verify `host_init_verifier` passes across all init rc files (already fixed 3 of 8).
4. Flash and boot test on PinePhone (GloDroid AOSP15) or TCL T607DL device.
5. If boot fails, debug init ramdisk, AVB verification, and kernel command line.

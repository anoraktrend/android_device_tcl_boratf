# Vendored from LineageOS/android_device_lineage_sepolicy @ lineage-24.0
# (the libion policy does not exist in the lineage-23.2 cycle; the stock
# mt6765 vendor still links libion, so the rules must ship from the device
# tree). Paths repointed to DEVICE_PATH.
ifneq ($(TARGET_USES_PREBUILT_VENDOR_SEPOLICY), true)
BOARD_VENDOR_SEPOLICY_DIRS += \
    $(DEVICE_PATH)/sepolicy/libion/vendor
endif

SYSTEM_EXT_PRIVATE_SEPOLICY_DIRS += \
    $(DEVICE_PATH)/sepolicy/libion/system_ext/private

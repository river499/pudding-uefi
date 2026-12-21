# pudding-uefi

Mu-Silicium UEFI platform package for **Xiaomi 17** (`pudding`, SM8850 / Canoe).

Derived from [`Typeun/myron-uefi`](https://github.com/Typeun/myron-uefi) (same SM8850).
Driver binaries come from the shared upstream `aston` package, so no device-specific
`Binaries/pudding/` is needed.

This repo builds `SILICIUM_UEFI.fd` on ubuntu-24.04 via `.github/workflows/build.yml`.

## Layout

- `Platforms/Xiaomi/puddingPkg/` - board package (dsc/fdf/inc/Library)
- `Resources/Configs/pudding.toml` - FD base `0xA7100000` + `0x300000`, boot image v0
- `Resources/DTBs/pudding.dtb` - stock Canoe base DTB (576,011 bytes, FDT v17)
- `validate_memory_map.py` - generic memory-map validator (board-agnostic)

## Memory map

`MemoryMapLib.c` was generated from the live device's `/proc/device-tree/reserved-memory/*/reg`
via root dump: 48 reserved ranges + 4 UEFI-owned regions, validated with no overlaps.

## License

BSD-2-Clause-Patent (following Mu-Silicium / myron-uefi).

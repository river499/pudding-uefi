"""Build-only overlay for the RAM-only DarwinBoot -> XNU Stage 0 handoff."""
from pathlib import Path
import subprocess
import sys

mu = Path('Mu-Silicium')
pkg = mu / 'Platforms/Xiaomi/puddingPkg'


def replace(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f'{path}: expected unique anchor {old!r}')
    path.write_text(text.replace(old, new))


modules = '''  INF MdeModulePkg/Universal/PCD/Dxe/Pcd.inf
  INF MdeModulePkg/Universal/DevicePathDxe/DevicePathDxe.inf
  INF SiliciumPkg/Drivers/SimpleFbDxe/SimpleFbDxe.inf
  INF UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf
  INF MdeModulePkg/Universal/Disk/DiskIoDxe/DiskIoDxe.inf
  INF MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf
  INF MdeModulePkg/Universal/Disk/UnicodeCollation/EnglishDxe/EnglishDxe.inf
  INF FatPkg/EnhancedFatDxe/Fat.inf
  INF DarwinBootPkg/Driver/DarwinBoot.inf
  INF UniXNUPkg/Library/UniXNULib/MainlineBoot.inf
'''

fdf = pkg / 'pudding.fdf'
source = fdf.read_text()
replace(fdf, source[source.index('  !include Include/APRIORI.inc'):source.index('[FV.FVMAIN_COMPACT]')],
        '  APRIORI DXE {\n' + modules + '  }\n  INF MdeModulePkg/Core/Dxe/DxeMain.inf\n' + modules + '\n')

dsc = pkg / 'pudding.dsc'
replace(dsc, dsc.read_text()[dsc.read_text().index('[Components]'):], '''[Components]
  MdeModulePkg/Universal/DevicePathDxe/DevicePathDxe.inf
  UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf
  MdeModulePkg/Universal/Disk/DiskIoDxe/DiskIoDxe.inf
  MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf
  MdeModulePkg/Universal/Disk/UnicodeCollation/EnglishDxe/EnglishDxe.inf
  FatPkg/EnhancedFatDxe/Fat.inf
  SiliciumPkg/Drivers/SimpleFbDxe/SimpleFbDxe.inf
  DarwinBootPkg/Driver/DarwinBoot.inf
  UniXNUPkg/Library/UniXNULib/MainlineBoot.inf

[LibraryClasses]
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
''')

# Keep the entry argument in a callee-saved register through stack setup.
# An arbitrary scratch address is not accessible once MemoryPeim enables MMU.
sec = mu / 'Silicon/Silicium/SiliciumPkg/Sec/Sec.c'
replace(sec, '#include "Sec.h"\n', '''#include "Sec.h"

STATIC CONST EFI_GUID mPuddingEntryArgHobGuid = {
  0xDAEE82E6, 0x8090, 0x4E72, { 0xBF, 0xB9, 0x78, 0xC1, 0x3C, 0xD4, 0xE3, 0x59 }
};
''')
replace(sec, 'SecEntry (VOID)', 'SecEntry (UINT64 Dtb, UINT64 SourceFd)')
replace(sec, 'SecMain (VOID)', 'SecMain (UINT64 Dtb, UINT64 SourceFd)')
replace(sec, '  SecMain ();', '  SecMain (Dtb, SourceFd);')
replace(sec, '  // Build CPU HOB\n', '''  // The consumer checks the full range before dereferencing Dtb.
  {
    UINT64 *HobDtb = BuildGuidHob (&mPuddingEntryArgHobGuid, 2 * sizeof (UINT64));
    if (HobDtb != NULL) {
      HobDtb[0] = Dtb;
      HobDtb[1] = SourceFd;
    }
  }

  // Build CPU HOB
''')
entry = mu / 'Silicon/Silicium/SiliciumPkg/Sec/AArch64/ModuleEntryPoint.S'
replace(entry, 'ASM_FUNC (_ModuleEntryPoint)\n  // Do Platform Specific Initialization\n', '''ASM_FUNC (_ModuleEntryPoint)
  // Preserve the DTB pointer supplied by BootShim before x0 is scratch.
  mov   x19, x0
  // The pinned 160-byte shim leaves its ADR x1, +160 intact.
  mov   x20, x1

  // Do Platform Specific Initialization
''')
replace(entry, '  ldr   x0, =ASM_PFX (SecEntry)', '  ldr   x16, =ASM_PFX (SecEntry)')
replace(entry, '  blr   x0', '  mov   x1, x20\n  mov   x0, x19\n  blr   x16')

# The measured DRAM bank ends at XBL_RAMDUMP. Exclude the FD, never give
# incoming boot data to the page allocator, and validate the resulting map.
memory = pkg / 'Library/MemoryMapLib/MemoryMapLib.c'
replace(memory, '  // UEFI/XNU-owned regions:', '''  {"BootDataLo", 0xC4800000, 0x02100000, AddMem, MEM_RES, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},
  {"BootDataHi", 0xC6C00000, 0x10C00000, AddMem, MEM_RES, SYS_MEM_CAP, Reserv, WRITE_BACK_XN},
  // UEFI/XNU-owned regions:''')
subprocess.run([sys.executable, str(Path(__file__).with_name('validate_memory_map.py')),
                str(memory), '--fd-base', '0xC6900000', '--fd-size', '0x300000'], check=True)

ram = mu / 'UniXNU-package/UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.c'
replace(ram, '#define RAM_BLOCK_SIZE  512', '''#define RAM_BLOCK_SIZE  512
#define PUDDING_FAT_BYTES  0x06000000ULL

// Private, volatile DXE status, shared only with the observation driver.
STATIC EFI_GUID mProbeGuid = { 0x808a0964, 0x2cae, 0x4c4c, { 0x90, 0xdd, 0xe6, 0x93, 0xd2, 0xe3, 0x2b, 0xa8 } };
STATIC UINT64 mProbe[7]; // Step, DTB, initrd start/end, source FD, transport, DarwinBoot

STATIC BOOLEAN BootRange (UINT64 Base, UINT64 Bytes)
{
  return (Bytes != 0) &&
         (((Base >= 0xC4800000ULL) && (Base < 0xC6900000ULL) && (Bytes <= 0xC6900000ULL - Base)) ||
          ((Base >= 0xC6C00000ULL) && (Base < 0xD7800000ULL) && (Bytes <= 0xD7800000ULL - Base)));
}

// Android can concatenate vendor ramdisks, the generic image and bootconfig.
// Limit the search to the declared initrd and expose exactly the pinned FAT.
STATIC UINT64 FindPuddingFat (UINT64 Start, UINT64 End)
{
  CONST UINT8 *P;
  if ((End <= Start) || (End - Start < PUDDING_FAT_BYTES) || !BootRange (Start, End - Start)) {
    return 0;
  }
  while (Start <= End - PUDDING_FAT_BYTES) {
    P = ScanMem8 ((VOID *)(UINTN)Start, (UINTN)(End - PUDDING_FAT_BYTES - Start + 1), 0xEB);
    if (P == NULL) {
      break;
    }
    if ((P[1] == 0x58) && (P[2] == 0x90) && (CompareMem (P + 3, "MTOO4043", 8) == 0) &&
        (ReadUnaligned16 ((CONST UINT16 *)(P + 11)) == RAM_BLOCK_SIZE) && (P[13] == 2) &&
        (ReadUnaligned32 ((CONST UINT32 *)(P + 32)) == PUDDING_FAT_BYTES / RAM_BLOCK_SIZE) &&
        (CompareMem (P + 71, "PUDDINGESP FAT32   ", 19) == 0) && (P[510] == 0x55) && (P[511] == 0xAA)) {
      // RuntimeDxe is excluded. Use BaseLib, not the uninstalled boot service.
      if (CalculateCrc32 ((VOID *)P, PUDDING_FAT_BYTES) == 0x448B73B3U) {
        return (UINTN)P;
      }
      return 0;
    }
    Start = (UINTN)P + 1;
  }
  return 0;
}''')
replace(ram, '  Hob = GetFirstGuidHob (&mEntryArgHobGuid);', '''  EFI_HANDLE ProbeHandle = NULL;
  UINT64 SourceFd;
  gBS->InstallProtocolInterface (&ProbeHandle, &mProbeGuid, EFI_NATIVE_INTERFACE, mProbe);
  Hob = GetFirstGuidHob (&mEntryArgHobGuid);''')
replace(ram, '  Dtb = ReadUnaligned64 ((CONST UINT64 *)GET_GUID_HOB_DATA (Hob));', '''  if (GET_GUID_HOB_DATA_SIZE (Hob) < 2 * sizeof (UINT64)) {
    return EFI_SUCCESS;
  }
  Dtb = ReadUnaligned64 ((CONST UINT64 *)GET_GUID_HOB_DATA (Hob));
  SourceFd = ReadUnaligned64 ((CONST UINT64 *)GET_GUID_HOB_DATA (Hob) + 1);
  mProbe[4] = SourceFd;
  mProbe[1] = Dtb;
  mProbe[5] = 1;
  if ((SourceFd >= 160) && (((SourceFd - 160) & 0xFFF) == 0) &&
      BootRange (SourceFd - 160, 160 + 0x300000 + PUDDING_FAT_BYTES)) {
    CONST UINT8 *Header = (CONST UINT8 *)(UINTN)(SourceFd - 160);
    mProbe[5] = 2;
    if ((ReadUnaligned64 ((CONST UINT64 *)(Header + 16)) == 160 + 0x300000 + PUDDING_FAT_BYTES) &&
        (ReadUnaligned32 ((CONST UINT32 *)(Header + 56)) == 0x644D5241) &&
        (CompareMem (Header + 160 + 40, "_FVH", 4) == 0)) {
      mProbe[5] = 3;
      mProbe[2] = SourceFd + 0x300000;
      mProbe[3] = mProbe[2] + PUDDING_FAT_BYTES;
      PublishInitrd (NULL);
      if (mProbe[0] >= 4) {
        return EFI_SUCCESS;
      }
    }
  }''')
replace(ram, '  if ((Dtb == 0) || ((Dtb & 3) != 0) || (FdtCheckHeader ((VOID *)(UINTN)Dtb) != 0)) {', '''  mProbe[0] = 1;
  mProbe[1] = Dtb;
  if (((Dtb & 7) != 0) || !BootRange (Dtb, 40) ||
      !BootRange (Dtb, FdtTotalSize ((VOID *)(UINTN)Dtb)) ||
      (FdtTotalSize ((VOID *)(UINTN)Dtb) > 0x400000) ||
      (FdtCheckHeader ((VOID *)(UINTN)Dtb) != 0)) {''')
replace(ram, '  PublishInitrd ((VOID *)(UINTN)Dtb);', '''  mProbe[0] = 2;
  PublishInitrd ((VOID *)(UINTN)Dtb);''')
replace(ram, '  Chosen = FdtPathOffset (Fdt, "/chosen");', '''  if (Fdt == NULL) {
    Start = mProbe[2];
    End = mProbe[3];
    goto ValidateFat;
  }
  Chosen = FdtPathOffset (Fdt, "/chosen");''')
replace(ram, '  if (End <= Start) {', '''ValidateFat:
  mProbe[0] = 3;
  mProbe[2] = Start;
  mProbe[3] = End;
  if (Fdt != NULL) {
    mProbe[5] = ((End <= Start) || (End - Start < PUDDING_FAT_BYTES)) ? 4 :
                (!BootRange (Start, End - Start) ? 5 : 6);
  }
  Start = FindPuddingFat (Start, End);
  if (Start == 0) {''')
replace(ram, '  mRamBase = (UINT8 *)(UINTN)Start;', '''  mProbe[0] = 4;
  mProbe[5] = (Fdt == NULL) ? 7 : 8;
  End = Start + PUDDING_FAT_BYTES;
  mRamBase = (UINT8 *)(UINTN)Start;''')
replace(ram, '  DEBUG ((DEBUG_ERROR, "UNIXNURAMDISK: initrd block device', '''  if (!EFI_ERROR (Status)) {
    mProbe[0] = 5;
  }
  DEBUG ((DEBUG_ERROR, "UNIXNURAMDISK: initrd block device''')
# Read-only DarwinBoot preflight. Leave boot services and the original memory
# layout intact even on successful parsing. The normal cleanup path frees all inputs.
darwin = mu / 'UniXNU-darwinboot/DarwinBootPkg/Driver/DarwinBoot.c'
replace(darwin, '  (VOID)This;', '''  STATIC EFI_GUID ProbeGuid = { 0x808a0964, 0x2cae, 0x4c4c, { 0x90, 0xdd, 0xe6, 0x93, 0xd2, 0xe3, 0x2b, 0xa8 } };
  UINT64 *Probe = NULL;
  if (EFI_ERROR (gBS->LocateProtocol (&ProbeGuid, NULL, (VOID **)&Probe)) || (Probe == NULL)) {
    return EFI_NOT_READY;
  }
  Probe[6] = 1;
  (VOID)This;''')
replace(darwin, '  ZeroMem (CommandLine, sizeof (CommandLine));', '''  if ((Request->RamdiskSize != 1155216) || (Request->Ramdisk == NULL) ||
      (CalculateCrc32 ((VOID *)Request->Ramdisk, Request->RamdiskSize) != 0xB96D2613U)) {
    return EFI_COMPROMISED_DATA;
  }
  Probe[6] = 2;
  ZeroMem (CommandLine, sizeof (CommandLine));''')
replace(darwin, '  Status = ParseKernel (Image, ImageSize, &Kernel);', '''  if ((ImageSize != 93700096) || (CalculateCrc32 (Image, ImageSize) != 0x6D60CCB6U)) {
    Status = EFI_COMPROMISED_DATA;
    goto Fail;
  }
  Probe[6] = 3;
  Status = ParseKernel (Image, ImageSize, &Kernel);''')
replace(darwin, '  Length = StrSize (Request->KernelPath);', '''  Probe[6] = 4;
  Length = StrSize (Request->KernelPath);''')
replace(darwin, '  if (KeepPacked && (!RamdiskPacked', '''  if ((TreeSize != 14568) || (CalculateCrc32 (Tree, TreeSize) != 0xDE92E3E7U)) {
    Status = EFI_COMPROMISED_DATA;
    goto Fail;
  }
  Probe[6] = 5;
  if (KeepPacked && (!RamdiskPacked''')
replace(darwin, '  Status = ReadBootVideo (Video);', '''  if ((TrustCaches == NULL) || (TrustCacheSize != 91753) ||
      (CalculateCrc32 (TrustCaches, TrustCacheSize) != 0x4DA78890U)) {
    Status = EFI_COMPROMISED_DATA;
    goto Fail;
  }
  Probe[6] = 6;
  Status = ReadBootVideo (Video);''')
replace(darwin, '  RamdiskBytes = ALIGN_VALUE (KeepPacked ?', '''  if ((Video[0] == 0xFC800000ULL) && (WindowSize == 0x130000000ULL)) {
    Probe[6] = 7;
  }
  Status = EFI_ABORTED;
  goto Fail;
  RamdiskBytes = ALIGN_VALUE (KeepPacked ?''')
print('pudding mainline: verify DarwinBoot inputs, always stop before allocation')

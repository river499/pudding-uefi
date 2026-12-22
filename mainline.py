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
replace(sec, 'SecEntry (VOID)', 'SecEntry (UINT64 Dtb)')
replace(sec, 'SecMain (VOID)', 'SecMain (UINT64 Dtb)')
replace(sec, '  SecMain ();', '  SecMain (Dtb);')
replace(sec, '  // Build CPU HOB\n', '''  // The consumer checks the full range before dereferencing Dtb.
  {
    UINT64 *HobDtb = BuildGuidHob (&mPuddingEntryArgHobGuid, sizeof (Dtb));
    if (HobDtb != NULL) {
      *HobDtb = Dtb;
    }
  }

  // Build CPU HOB
''')
entry = mu / 'Silicon/Silicium/SiliciumPkg/Sec/AArch64/ModuleEntryPoint.S'
replace(entry, 'ASM_FUNC (_ModuleEntryPoint)\n  // Do Platform Specific Initialization\n', '''ASM_FUNC (_ModuleEntryPoint)
  // Preserve the DTB pointer supplied by BootShim before x0 is scratch.
  mov   x19, x0

  // Do Platform Specific Initialization
''')
replace(entry, '  ldr   x0, =ASM_PFX (SecEntry)', '  ldr   x16, =ASM_PFX (SecEntry)')
replace(entry, '  blr   x0', '  mov   x0, x19\n  blr   x16')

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
STATIC UINT64 mProbe[4]; // Last completed step, DTB, initrd start, initrd end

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
      return (UINTN)P;
    }
    Start = (UINTN)P + 1;
  }
  return 0;
}''')
replace(ram, '  Hob = GetFirstGuidHob (&mEntryArgHobGuid);', '''  EFI_HANDLE ProbeHandle = NULL;
  gBS->InstallProtocolInterface (&ProbeHandle, &mProbeGuid, EFI_NATIVE_INTERFACE, mProbe);
  Hob = GetFirstGuidHob (&mEntryArgHobGuid);''')
replace(ram, '  if ((Dtb == 0) || ((Dtb & 3) != 0) || (FdtCheckHeader ((VOID *)(UINTN)Dtb) != 0)) {', '''  mProbe[0] = 1;
  mProbe[1] = Dtb;
  if (((Dtb & 7) != 0) || !BootRange (Dtb, 40) ||
      !BootRange (Dtb, FdtTotalSize ((VOID *)(UINTN)Dtb)) ||
      (FdtTotalSize ((VOID *)(UINTN)Dtb) > 0x400000) ||
      (FdtCheckHeader ((VOID *)(UINTN)Dtb) != 0)) {''')
replace(ram, '  PublishInitrd ((VOID *)(UINTN)Dtb);', '''  mProbe[0] = 2;
  PublishInitrd ((VOID *)(UINTN)Dtb);''')
replace(ram, '  if (End <= Start) {', '''  mProbe[0] = 3;
  mProbe[2] = Start;
  mProbe[3] = End;
  Start = FindPuddingFat (Start, End);
  if (Start == 0) {''')
replace(ram, '  mRamBase = (UINT8 *)(UINTN)Start;', '''  mProbe[0] = 4;
  End = Start + PUDDING_FAT_BYTES;
  mRamBase = (UINT8 *)(UINTN)Start;''')
replace(ram, '  DEBUG ((DEBUG_ERROR, "UNIXNURAMDISK: initrd block device', '''  if (!EFI_ERROR (Status)) {
    mProbe[0] = 5;
  }
  DEBUG ((DEBUG_ERROR, "UNIXNURAMDISK: initrd block device''')
print('pudding mainline: bounded FAT discovery and loader preflight')

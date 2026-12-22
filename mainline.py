"""Build-only overlay for the RAM-only DarwinBoot -> XNU Stage 0 handoff."""
from pathlib import Path

mu = Path('Mu-Silicium')
pkg = mu / 'Platforms/Xiaomi/puddingPkg'


def replace(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise ValueError(f'{path}: expected unique anchor {old!r}')
    path.write_text(text.replace(old, new))


modules = '''  INF MdeModulePkg/Universal/PCD/Dxe/Pcd.inf
  INF ArmPkg/Drivers/CpuDxe/CpuDxe.inf
  INF ArmPkg/Drivers/ArmGicDxe/ArmGicDxe.inf
  INF ArmPkg/Drivers/TimerDxe/TimerDxe.inf
  INF MdeModulePkg/Universal/DevicePathDxe/DevicePathDxe.inf
  INF UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf
  INF MdeModulePkg/Universal/Disk/DiskIoDxe/DiskIoDxe.inf
  INF MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf
  INF MdeModulePkg/Universal/Disk/UnicodeCollation/EnglishDxe/EnglishDxe.inf
  INF FatPkg/EnhancedFatDxe/Fat.inf
  INF SiliciumPkg/Drivers/SimpleFbDxe/SimpleFbDxe.inf
  INF DarwinBootPkg/Driver/DarwinBoot.inf
  INF UniXNUPkg/Library/UniXNULib/MainlineBoot.inf
'''

fdf = pkg / 'pudding.fdf'
source = fdf.read_text()
replace(fdf, source[source.index('  !include Include/APRIORI.inc'):source.index('[FV.FVMAIN_COMPACT]')],
        '  APRIORI DXE {\n' + modules + '  }\n  INF MdeModulePkg/Core/Dxe/DxeMain.inf\n' + modules + '\n')

dsc = pkg / 'pudding.dsc'
replace(dsc, dsc.read_text()[dsc.read_text().index('[Components]'):], '''[Components]
  ArmPkg/Drivers/CpuDxe/CpuDxe.inf
  ArmPkg/Drivers/ArmGicDxe/ArmGicDxe.inf
  ArmPkg/Drivers/TimerDxe/TimerDxe.inf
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

# Mu-Silicium's pinned SEC does not publish the entry-argument HOB expected
# by UniXNURamDiskDxe. Preserve the DTB pointer passed by BootShim in x0,
# then publish it after the HOB list exists. This is the only new side effect:
# a GUID HOB in normal DXE heap, never a firmware variable or disk write.
sec = mu / 'Silicon/Silicium/SiliciumPkg/Sec/Sec.c'
replace(sec, '#include "Sec.h"\n', '''#include "Sec.h"

STATIC CONST EFI_GUID mPuddingEntryArgHobGuid = {
  0xDAEE82E6, 0x8090, 0x4E72, { 0xBF, 0xB9, 0x78, 0xC1, 0x3C, 0xD4, 0xE3, 0x59 }
};
''')
replace(sec, '  // Build CPU HOB\n', '''  // Publish the bootloader's DTB pointer for UniXNURamDiskDxe.
  {
    UINT64 Dtb = *(volatile UINT64 *)(UINTN)0xA70FF000;
    if ((Dtb != 0) && ((Dtb & 3) == 0)) {
      UINT64 *HobDtb = BuildGuidHob (&mPuddingEntryArgHobGuid, sizeof (Dtb));
      if (HobDtb != NULL) {
        *HobDtb = Dtb;
      }
    }
  }

  // Build CPU HOB
''')
entry = mu / 'Silicon/Silicium/SiliciumPkg/Sec/AArch64/ModuleEntryPoint.S'
replace(entry, 'ASM_FUNC (_ModuleEntryPoint)\n  // Do Platform Specific Initialization\n', '''ASM_FUNC (_ModuleEntryPoint)
  // Preserve the DTB pointer supplied by BootShim before x0 is scratch.
  ldr   x1, =0xA70FF000
  str   x0, [x1]

  // Do Platform Specific Initialization
''')
print('pudding mainline: DXE -> FAT payload -> DarwinBoot -> XNU')

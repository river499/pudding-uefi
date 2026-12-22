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
print('pudding mainline: DXE -> FAT payload -> DarwinBoot -> XNU')

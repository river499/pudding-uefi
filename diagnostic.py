"""Build-only overlay for the pudding SEC -> GOP -> UniXNU renderer test."""
from pathlib import Path

mu = Path('Mu-Silicium')
pkg = mu / 'Platforms/Xiaomi/puddingPkg'
sil = mu / 'Silicon/Silicium/SiliciumPkg'

def replace(path, old, new):
    s = path.read_text()
    if s.count(old) != 1:
        raise ValueError(f'{path}: expected unique anchor {old!r}')
    path.write_text(s.replace(old, new))

# Limit the FV to DXE core, PCD, SimpleFb and the read-only menu driver.
fdf = pkg / 'pudding.fdf'
source = fdf.read_text()
modules = '''  INF MdeModulePkg/Universal/PCD/Dxe/Pcd.inf
  INF ArmPkg/Drivers/CpuDxe/CpuDxe.inf
  INF ArmPkg/Drivers/ArmGicDxe/ArmGicDxe.inf
  INF ArmPkg/Drivers/TimerDxe/TimerDxe.inf
  INF SiliciumPkg/Drivers/SimpleFbDxe/SimpleFbDxe.inf
  INF UniXNUPkg/Library/UniXNULib/MenuPreview.inf
'''
replace(fdf, source[source.index('  !include Include/APRIORI.inc'):source.index('[FV.FVMAIN_COMPACT]')],
        '  APRIORI DXE {\n' + modules + '  }\n  INF MdeModulePkg/Core/Dxe/DxeMain.inf\n' + modules + '\n')
dsc = pkg / 'pudding.dsc'
replace(dsc, dsc.read_text()[dsc.read_text().index('[Components]'):], '''[Components]
  ArmPkg/Drivers/CpuDxe/CpuDxe.inf
  ArmPkg/Drivers/ArmGicDxe/ArmGicDxe.inf
  ArmPkg/Drivers/TimerDxe/TimerDxe.inf
  UniXNUPkg/Library/UniXNULib/MenuPreview.inf

[LibraryClasses]
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf
''')

# Eight 16-row white stripes separated by black gaps, within the first MiB.
# Use scalar stores: SEC may still be running with the MMU disabled.
def stripe(n):
    assert 0 <= n < 8
    return '''  {
    volatile UINT32 *Pixels = (volatile UINT32 *)(UINTN)(0xFC800000U + %dU * 24U * 1220U * 4U);
    for (UINTN I = 0; I < 24U * 1220U; I++) {
      Pixels[I] = (I < 16U * 1220U) ? 0xFFFFFFFFU : 0xFF000000U;
    }
    __asm__ __volatile__ ("dsb sy" ::: "memory");
  }
''' % n

sec = sil / 'Sec/Sec.c'
dxe = mu / 'Mu_Basecore/MdeModulePkg/Core/Dxe/DxeMain/DxeMain.c'
fb = sil / 'Drivers/SimpleFbDxe/SimpleFb.c'
for i, (path, point) in enumerate([
    (sec, '  // Disable Data Cache'),
    (sec, '  // Initialize Memory'),
    (sec, '  // Build CPU HOB'),
    (sec, '  // Decompress all FVs'),
    (sec, '  // Load DXE Core'),
    (dxe, '  VectorInfoList = NULL;'),
    (dxe, '  CoreDispatcher ();'),
    (fb, '  // Get Frame Buffer Infos\n  Status = GetFrameBufferInfos')]):
    replace(path, point, stripe(i) + point)

# A green band requires successful GOP registration and VideoFill. On failure
# leave the last white stripe visible. The preview runs after SimpleFb.
replace(fb, '  return EFI_SUCCESS;\n\ncleanup:', '''  if (!EFI_ERROR (Status)) {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL Green = { 0, 255, 0, 255 };
    Status = mFrameBuffer.Blt (&mFrameBuffer, &Green, EfiBltVideoFill, 0, 0, 0, 240, 1220, 180, 0);
    if (!EFI_ERROR (Status)) {
      __asm__ __volatile__ ("dsb sy" ::: "memory");
    }
  }
  return Status;

cleanup:''')
print('pudding menu diagnostic: SEC -> SimpleFb -> UniXNU renderer')

// SPDX-License-Identifier: BSD-2-Clause-Patent
// RAM-only DarwinBoot input check. Never enter XNU in this diagnostic.
#include "Internal.h"
#include <Library/ArmSmcLib.h>
#include <Library/TimerLib.h>

STATIC EFI_GUID mProbeGuid = { 0x808a0964, 0x2cae, 0x4c4c, { 0x90, 0xdd, 0xe6, 0x93, 0xd2, 0xe3, 0x2b, 0xa8 } };

STATIC VOID Mark (UINTN Step)
{
  EFI_GRAPHICS_OUTPUT_PROTOCOL *Gop;
  EFI_GRAPHICS_OUTPUT_BLT_PIXEL Pixel = { 0xE0, 0xB0, 0x20, 0 };
  if (!EFI_ERROR (gBS->LocateProtocol (&gEfiGraphicsOutputProtocolGuid, NULL, (VOID **)&Gop)) &&
      (Gop->Mode != NULL) && (Gop->Mode->Info != NULL) &&
      (Gop->Mode->Info->HorizontalResolution >= 640) && (Gop->Mode->Info->VerticalResolution >= 320)) {
    Gop->Blt (Gop, &Pixel, EfiBltVideoFill, 0, 0, 80 + 120 * Step, 240, 96, 64, 0);
  }
}

STATIC
VOID
EFIAPI
MainlineReset (
  VOID
  )
{
  ARM_SMC_ARGS Reset = { 0 };

  Reset.Arg0 = 0x84000009U;
  __asm__ __volatile__ ("dsb sy" ::: "memory");
  ArmCallSmc (&Reset);
  for (;;) {
    __asm__ __volatile__ ("wfe");
  }
}

STATIC
VOID
ShowStatus (
  IN UNIXNU_UI      *Ui,
  IN UNIXNU_CONFIG  *Config,
  IN UINTN          Line,
  IN CONST CHAR16   *Text
  )
{
  if ((Ui->Mode == UniXNUUiGraphics) && (Config->EntryCount != 0)) {
    UniXNUUiDrawStatus (Ui, Line, Text);
  }
}

EFI_STATUS
EFIAPI
MainlineBootEntry (
  IN EFI_HANDLE        ImageHandle,
  IN EFI_SYSTEM_TABLE  *SystemTable
  )
{
  STATIC UNIXNU_CONFIG Config;
  STATIC UNIXNU_UI Ui;
  UNIXNU_LOADER_PROTOCOL *Loader = NULL;
  UNIXNU_LOADER_BOOT_REQUEST Request;
  VOID *Seed = NULL;
  UINTN SeedSize = 0;
  EFI_STATUS Status = EFI_NOT_READY;
  EFI_SIMPLE_FILE_SYSTEM_PROTOCOL *Fs;
  UINT64 *Probe = NULL;
  UINTN Stage = 0;
  UINTN Selected = (UINTN)-1;
  UINTN Index;
  CHAR16 Line[96];
  UINTN WaitSeconds;

  Mark (0);
  if (!EFI_ERROR (gBS->LocateProtocol (&mProbeGuid, NULL, (VOID **)&Probe)) &&
      (Probe != NULL) && (Probe[0] <= 5)) {
    Stage = (UINTN)Probe[0];
  }
  UniXNULogInit ();
  Mark (1);
  UniXNUConnectAll ();
  Mark (2);
  if ((Stage == 5) && !EFI_ERROR (gBS->LocateProtocol (&gEfiSimpleFileSystemProtocolGuid, NULL, (VOID **)&Fs))) {
    Stage = 6;
  }
  UniXNUConfigLoad (ImageHandle, &Config);
  Mark (3);

  for (Index = 0; Index < Config.EntryCount; Index++) {
    if (Config.Entries[Index].Type == UniXNUEntryXnu) {
      Selected = Index;
      break;
    }
  }
  if ((Stage == 6) && (Config.Volume != NULL) && (Config.Error[0] == 0)) {
    Stage = 7;
    if (Selected != (UINTN)-1) {
      Stage = 8;
      if (!EFI_ERROR (gBS->LocateProtocol (&gUniXNULoaderProtocolGuid, NULL, (VOID **)&Loader)) &&
          (Loader->Boot != NULL) && ((Loader->Revision == UNIXNU_LOADER_REVISION_1) ||
                                    (Loader->Revision == UNIXNU_LOADER_REVISION))) {
        Stage = 9;
      }
    }
  }
  // Call only the pinned loader. UniXNUBootEntry would set entry variables.
  WaitSeconds = 60;
  if ((Stage == 9) && (Probe != NULL) && (Probe[5] == 7) &&
      (Config.Entries[Selected].Volume == Config.Volume) &&
      (Config.Entries[Selected].Initrd != NULL) && (Config.Entries[Selected].Path != NULL)) {
    Status = UniXNUReadFile (Config.Volume, Config.Entries[Selected].Initrd, &Seed, &SeedSize);
    if (!EFI_ERROR (Status)) {
      ZeroMem (&Request, sizeof (Request));
      Request.Volume = Config.Volume;
      Request.KernelPath = Config.Entries[Selected].Path;
      Request.BootArgs = Config.Entries[Selected].Args;
      Request.Ramdisk = Seed;
      Request.RamdiskSize = SeedSize;
      Status = Loader->Boot (Loader, &Request);
      FreePool (Seed);
      if ((Probe[6] >= 1) && (Probe[6] <= 7)) {
        WaitSeconds = 60 + 20 * Probe[6];
      }
    }
  }
  Mark (4);

  UniXNUUiInit (&Config, &Ui);
  if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
    UniXNUUiDrawFrame (&Ui, &Config);
    for (Index = 0; Index < Config.EntryCount; Index++) {
      UniXNUUiDrawEntry (&Ui, &Config, Index, Index == Config.DefaultIndex);
    }
  }

  UnicodeSPrint (Line, sizeof (Line), L"RAM %u  DarwinBoot %u / 7", (UINT32)Stage,
                 Probe != NULL ? (UINT32)Probe[6] : 0U);
  ShowStatus (&Ui, &Config, 0, Line);
  for (UINTN Seconds = WaitSeconds; Seconds != 0; --Seconds) {
    if ((Probe != NULL) && (Seconds % 12 >= 8)) {
      UnicodeSPrint (Line, sizeof (Line), L"Loader stop: %r", Status);
    } else if ((Probe != NULL) && (Seconds % 12 >= 4)) {
      UnicodeSPrint (Line, sizeof (Line), L"RD %lx-%lx", Probe[2], Probe[3]);
    } else {
      UnicodeSPrint (Line, sizeof (Line), L"Reset in %u s", (UINT32)Seconds);
    }
    ShowStatus (&Ui, &Config, 1, Line);
    MicroSecondDelay (1000000);
  }
  MainlineReset ();
  return EFI_SUCCESS;
}

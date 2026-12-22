// SPDX-License-Identifier: BSD-2-Clause-Patent
// Minimal RAM-only mainline handoff. No variables, no BDS, no storage writes.
#include "Internal.h"
#include <Library/ArmSmcLib.h>
#include <Library/TimerLib.h>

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
  EFI_STATUS Status;
  UINTN Selected = (UINTN)-1;
  UINTN Index;
  CHAR16 Line[96];
  UINTN WaitSeconds = 60;

  UniXNULogInit ();
  UniXNUConnectAll ();
  UniXNUConfigLoad (ImageHandle, &Config);

  for (Index = 0; Index < Config.EntryCount; Index++) {
    if (Config.Entries[Index].Type == UniXNUEntryXnu) {
      Selected = Index;
      break;
    }
  }
  if (Config.Volume != NULL) {
    WaitSeconds = 100;
  }

  UniXNUUiInit (&Config, &Ui);
  if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
    UniXNUUiDrawFrame (&Ui, &Config);
    for (Index = 0; Index < Config.EntryCount; Index++) {
      UniXNUUiDrawEntry (&Ui, &Config, Index, Index == Config.DefaultIndex);
    }
  }

  if (Selected == (UINTN)-1) {
    ShowStatus (&Ui, &Config, 0,
                Config.Volume != NULL ? L"Payload loaded. No XNU entry." : L"No payload volume. Reset soon.");
    for (UINTN Seconds = WaitSeconds; Seconds != 0; --Seconds) {
      UnicodeSPrint (Line, sizeof (Line), L"Reset in %02u s", (UINT32)Seconds);
      ShowStatus (&Ui, &Config, 1, Line);
      MicroSecondDelay (1000000);
    }
    MainlineReset ();
  }

  UnicodeSPrint (Line, sizeof (Line), L"Starting %s", Config.Entries[Selected].Title);
  ShowStatus (&Ui, &Config, 0, Line);
  ShowStatus (&Ui, &Config, 1, L"DarwinBoot / XNU handoff");

  Status = UniXNUBootEntry (ImageHandle, &Config, &Config.Entries[Selected]);

  UnicodeSPrint (Line, sizeof (Line), L"XNU returned: %r", Status);
  ShowStatus (&Ui, &Config, 0, Line);
  for (UINTN Seconds = 140; Seconds != 0; --Seconds) {
    UnicodeSPrint (Line, sizeof (Line), L"Reset in %02u s", (UINT32)Seconds);
    ShowStatus (&Ui, &Config, 1, Line);
    MicroSecondDelay (1000000);
  }
  MainlineReset ();
  return EFI_SUCCESS;
}

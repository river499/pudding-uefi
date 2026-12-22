// SPDX-License-Identifier: BSD-2-Clause-Patent
// Built alongside the pinned UniXNULib sources. No BDS, variables or boot actions.
#include "Internal.h"
#include <Library/ArmSmcLib.h>
#include <Library/TimerLib.h>

EFI_STATUS
EFIAPI
MenuPreviewEntry (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  STATIC UNIXNU_CONFIG Config;
  STATIC UNIXNU_UI Ui;
  ARM_SMC_ARGS Reset = { 0 };
  CHAR16 Line[64];

  UniXNULogInit ();
  UniXNUConfigLoad (ImageHandle, &Config);
  UniXNUUiInit (&Config, &Ui);
  if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
    UnicodeSPrint (Ui.Info, sizeof (Ui.Info), L"Xiaomi 17  /  pudding  /  %ux%u", (UINT32)Ui.Width, (UINT32)Ui.Height);
    UniXNUUiDrawFrame (&Ui, &Config);
    for (UINTN I = 0; I < Config.EntryCount; I++) {
      UniXNUUiDrawEntry (&Ui, &Config, I, I == Config.DefaultIndex);
    }
    UniXNUUiDrawStatus (&Ui, 0, L"Display test only");
  }
  // This minimal FV has no timer interrupt driver, BDS or runtime reset
  // services. ArmArchTimerLib uses the architectural counter directly.
  for (UINTN Seconds = 20; Seconds != 0; --Seconds) {
    if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
      UnicodeSPrint (Line, sizeof (Line), L"Restart in %02u s", (UINT32)Seconds);
      UniXNUUiDrawStatus (&Ui, 1, Line);
    }
    MicroSecondDelay (1000000);
  }
  // pudding /soc/psci: arm,psci-1.0, method = smc. SYSTEM_RESET has no args.
  Reset.Arg0 = 0x84000009U;
  __asm__ __volatile__ ("dsb sy" ::: "memory");
  ArmCallSmc (&Reset);
  // A successful PSCI reset cannot return. Do not loop on a rejected call.
  if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
    UniXNUUiDrawStatus (&Ui, 1, L"Reset failed. Hold power.");
  }
  for (;;) {
    __asm__ __volatile__ ("wfe");
  }
}

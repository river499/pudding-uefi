// SPDX-License-Identifier: BSD-2-Clause-Patent
// Built alongside the pinned UniXNULib sources. No BDS, variables or boot actions.
#include "Internal.h"
#include <Library/ArmSmcLib.h>
#include <Library/TimerLib.h>

STATIC volatile UINTN mTimerTicks;

STATIC
VOID
EFIAPI
MenuTimerTick (
  IN EFI_EVENT Event,
  IN VOID *Context
  )
{
  (VOID)Event;
  (VOID)Context;
  mTimerTicks++;
}

EFI_STATUS
EFIAPI
MenuPreviewEntry (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  STATIC UNIXNU_CONFIG Config;
  STATIC UNIXNU_UI Ui;
  ARM_SMC_ARGS Reset = { 0 };
  CHAR16 Line[64];
  EFI_STATUS Status;
  EFI_EVENT Timer = NULL;
  UINTN Ticks;
  BOOLEAN TimerReady = FALSE;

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

  // Ask the DXE timer for 10 Hz callbacks. The busy wait below keeps this
  // diagnostic bounded even if no GIC interrupt arrives. TimerDxe installs
  // the Timer Architectural Protocol; GICv3 is driven by ArmGicDxe.
  Status = gBS->CreateEvent (EVT_TIMER, TPL_CALLBACK, MenuTimerTick, NULL, &Timer);
  if (!EFI_ERROR (Status)) {
    Status = gBS->SetTimer (Timer, TimerPeriodic, EFI_TIMER_PERIOD_MILLISECONDS (100));
    if (!EFI_ERROR (Status)) {
      TimerReady = TRUE;
    }
  }
  for (UINTN I = 0; TimerReady && I < 50 && mTimerTicks < 10; I++) {
    MicroSecondDelay (100000);
  }
  Ticks = mTimerTicks;
  if (Timer != NULL) {
    gBS->SetTimer (Timer, TimerCancel, 0);
    gBS->CloseEvent (Timer);
  }
  if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
    if (Ticks >= 10) {
      UnicodeSPrint (Line, sizeof (Line), L"Timer IRQ OK: %u ticks", (UINT32)Ticks);
      UniXNUUiDrawStatus (&Ui, 0, Line);
    } else {
      UnicodeSPrint (Line, sizeof (Line), L"Timer IRQ failed: %u ticks", (UINT32)Ticks);
      UniXNUUiDrawStatus (&Ui, 0, Line);
    }
  }
  // Different waits make the result observable from the host without serial:
  // success resets about 6 s after boot, failure about 30 s after boot.
  for (UINTN Seconds = Ticks >= 10 ? 4 : 20; Seconds != 0; --Seconds) {
    if ((Ui.Mode == UniXNUUiGraphics) && (Config.EntryCount != 0)) {
      UnicodeSPrint (Line, sizeof (Line), L"Reset in %02u s", (UINT32)Seconds);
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

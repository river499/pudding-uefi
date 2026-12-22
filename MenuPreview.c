// SPDX-License-Identifier: BSD-2-Clause-Patent
// Built alongside the pinned UniXNULib sources. No BDS, variables or boot actions.
#include "Internal.h"

EFI_STATUS
EFIAPI
MenuPreviewEntry (IN EFI_HANDLE ImageHandle, IN EFI_SYSTEM_TABLE *SystemTable)
{
  STATIC UNIXNU_CONFIG Config;
  STATIC UNIXNU_UI Ui;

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
    UniXNUUiDrawStatus (&Ui, 1, L"Hold power to reboot");
  }
  __asm__ __volatile__ ("dsb sy" ::: "memory");
  for (;;) {
    __asm__ __volatile__ ("wfe");
  }
}

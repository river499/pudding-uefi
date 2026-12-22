##
#  Copyright (c) 2011 - 2022, ARM Limited. All rights reserved.
#  Copyright (c) 2014, Linaro Limited. All rights reserved.
#  Copyright (c) 2015 - 2020, Intel Corporation. All rights reserved.
#  Copyright (c) 2018, Bingxing Wang. All rights reserved.
#  Copyright (c) Microsoft Corporation.
#
#  SPDX-License-Identifier: BSD-2-Clause-Patent
##

################################################################################
#
# Defines Section - statements that will be processed to create a Makefile.
#
################################################################################
[Defines]
  PLATFORM_NAME                  = pudding
  PLATFORM_GUID                  = 72D82B4A-28A3-4461-9920-EBD09F7F8CB2
  PLATFORM_VERSION               = 0.1
  DSC_SPECIFICATION              = 0x00010005
  OUTPUT_DIRECTORY               = Build/puddingPkg
  SUPPORTED_ARCHITECTURES        = AARCH64
  BUILD_TARGETS                  = RELEASE|DEBUG
  SKUID_IDENTIFIER               = DEFAULT
  FLASH_DEFINITION               = puddingPkg/pudding.fdf
  USE_CUSTOM_DISPLAY_DRIVER      = 0

  #
  # 0 = SM8550-AB
  # 1 = SM8550-AC
  #
  SOC_TYPE                       = 0   # 8-core SM8850-AC (myron default); if getvar shows -1-AD use 2

!include KailuaPkg/KailuaPkg.dsc.inc

[PcdsFixedAtBuild]
  #
  # DDR Memory
  #
  gArmTokenSpaceGuid.PcdSystemMemoryBase|0x81960000   # lowest usable DDR segment from live /proc/device-tree/memory/reg

  #
  # UEFI Stack
  #
  gArmPlatformTokenSpaceGuid.PcdCPUCoresStackBase|0xA760D000   # matches UEFI_Stack in MemoryMapLib.c (verified no overlap)
  gArmPlatformTokenSpaceGuid.PcdCPUCorePrimaryStackSize|0x40000

  #
  # SMBIOS
  #
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemManufacturer|"Xiaomi"
!if $(DEVICE_MODEL) == 0
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemModel|"Xiaomi 17"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailModel|"pudding"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailSku|"25113PN0EC"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemBoardModel|"canoe"
!elseif $(DEVICE_MODEL) == 1
  # The same board is sold as the Poco F8 Ultra in some markets.
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemModel|"Xiaomi 17"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailModel|"pudding"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemRetailSku|"25113PN0EC"
  gSiliciumPkgTokenSpaceGuid.PcdSmbiosSystemBoardModel|"canoe"
!endif

  #
  # Simple Frame Buffer
  #
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferWidth|1220
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferHeight|2656
  gSiliciumPkgTokenSpaceGuid.PcdFrameBufferColorDepth|32

  #
  # Platform PEI
  #
  gQcomPkgTokenSpaceGuid.PcdPlatformType|"LA"

[LibraryClasses]
  #
  # Memory Libraries
  #
  MemoryMapLib|puddingPkg/Library/MemoryMapLib/MemoryMapLib.inf

  #
  # QCOM Libraries
  #
  ConfigurationMapLib|puddingPkg/Library/ConfigurationMapLib/ConfigurationMapLib.inf

[Components]
  #
  # ACPI Tables
  #
  aston/AcpiTables.inf

  #
  # UniXNU and the XNU loader
  #
  UniXNUPkg/Application/UniXNU/UniXNU.inf
  UniXNUPkg/Driver/UniXNUDxe/UniXNUDxe.inf
  UniXNUPkg/Driver/UniXNURamDiskDxe/UniXNURamDiskDxe.inf
  DarwinBootPkg/Driver/DarwinBoot.inf

[LibraryClasses]
  UniXNULib|UniXNUPkg/Library/UniXNULib/UniXNULib.inf

#
# SM8850 (canoe) overrides: the inherited KailuaPkg include carries SM8550
# values. GIC bases measured on the live pudding device tree:
#   /proc/device-tree/soc/interrupt-controller@17000000  reg 0x17000000 + 0x10000
#                             ...@17000000/... reg 0x17080000 + 0x200000
# (opd2511 CanoePkg independently records the same 0x17000000 / 0x17080000.)
# Packaged GIC at 0x17100000 hangs the firmware right after BootShim.
#
[PcdsFixedAtBuild]
  gArmTokenSpaceGuid.PcdGicDistributorBase|0x17000000
  gArmTokenSpaceGuid.PcdGicRedistributorsBase|0x17080000
  gArmPlatformTokenSpaceGuid.PcdCoreCount|8
  gArmPlatformTokenSpaceGuid.PcdClusterCount|2

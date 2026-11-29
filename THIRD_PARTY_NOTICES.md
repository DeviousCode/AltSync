# Third-party software and artwork

AltSync is Copyright (C) 2026 SushiCode, AGPL-3.0-only. The official project
license is in LICENSE. Other components retain their own copyright and license.

The player bundle includes Python and Tcl/Tk, OpenSSL 3 (Apache-2.0), Pillow (MIT-CMU), mss (MIT), psutil
(BSD-3-Clause), pystray (LGPLv3), six (MIT), and the PyInstaller bootloader
(GPL with its distribution exception). Full installed license texts and tested
versions are collected by `tools/generate_notices.py` in THIRD_PARTY_LICENSES.
Dependency source download locations are recorded in DEPENDENCIES.json there.
These dependencies do not replace the application's AGPL license. The unchanged
LGPL library can be replaced by rebuilding from the provided application source
and the dependency's upstream source. The Windows build tools are not installed
on player computers.

The optional self-hosted backend uses discord.py (MIT) and aiohttp (Apache-2.0
and BSD components). Cloudflare's deployment/development tooling is not included
in the Windows player. See dependency package metadata for their full notices.

The owner supplied the application icon. The Horde-themed header is generated
artwork requested by the owner. World of Warcraft and Horde branding belong to
their respective owners; AltSync is an independent, unaffiliated project.

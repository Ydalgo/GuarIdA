# SPDX-FileCopyrightText: GuarIdA Contributors
# SPDX-License-Identifier: EUPL-1.2 OR AGPL-3.0-only

"""Manifiesto versionado e inmutable de herramientas externas del bunker (REM-P3-1 / AUD-09)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class EntradaManifiestoHerramienta:
    id: str
    version: str
    url_win_x64: Optional[str] = None
    url_linux_x64: Optional[str] = None
    sha256_win_x64: Optional[str] = None
    sha256_linux_x64: Optional[str] = None


MANIFIESTO_HERRAMIENTAS: dict[str, EntradaManifiestoHerramienta] = {
    "git": EntradaManifiestoHerramienta(
        id="git",
        version="2.47.0.windows.2",
        url_win_x64="https://github.com/git-for-windows/git/releases/download/v2.47.0.windows.2/MinGit-2.47.0.2-64-bit.zip",
        url_linux_x64=None,
        sha256_win_x64="c4a5d3a2adda98b25fe59349733fca56b3843360b962dba5535282a9d8120b31",
    ),
    "ripgrep": EntradaManifiestoHerramienta(
        id="ripgrep",
        version="14.1.1",
        url_win_x64="https://github.com/BurntSushi/ripgrep/releases/download/14.1.1/ripgrep-14.1.1-x86_64-pc-windows-msvc.zip",
        url_linux_x64="https://github.com/BurntSushi/ripgrep/releases/download/14.1.1/ripgrep-14.1.1-x86_64-unknown-linux-musl.tar.gz",
        sha256_win_x64="d0f534024c42afd6cb4d38907c25cd2b249b79bbe6cc1dbee8e3e37c2b6e25a1",
        sha256_linux_x64="4cf9f2741e6c465ffdb7c26f38056a59e2a2544b51f7cc128ef28337eeae4d8e",
    ),
    "ast-grep": EntradaManifiestoHerramienta(
        id="ast-grep",
        version="0.38.1",
        url_win_x64="https://github.com/ast-grep/ast-grep/releases/download/0.38.1/app-x86_64-pc-windows-msvc.zip",
        url_linux_x64="https://github.com/ast-grep/ast-grep/releases/download/0.38.1/app-x86_64-unknown-linux-gnu.zip",
    ),
    "cloudflared": EntradaManifiestoHerramienta(
        id="cloudflared",
        version="2025.4.0",
        url_win_x64="https://github.com/cloudflare/cloudflared/releases/download/2025.4.0/cloudflared-windows-amd64.exe",
        url_linux_x64="https://github.com/cloudflare/cloudflared/releases/download/2025.4.0/cloudflared-linux-amd64",
    ),
}

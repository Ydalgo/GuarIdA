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
        version="16.0.0",
        url_win_x64="https://github.com/BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0-x86_64-pc-windows-msvc.zip",
        url_linux_x64="https://github.com/BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0-x86_64-unknown-linux-musl.tar.gz",
        sha256_win_x64="f418ae83e63046a94a7b5f3a44bf3a169f66e689164856ecee02547131c73931",
        sha256_linux_x64="54268ab4643c00a290a29b0086066d64b36236dd805ec64629a86f9bd29fd0",
    ),
    "ast-grep": EntradaManifiestoHerramienta(
        id="ast-grep",
        version="0.51.4",
        url_win_x64="https://github.com/ast-grep/ast-grep/releases/download/0.51.4/app-x86_64-pc-windows-msvc.zip",
        url_linux_x64="https://github.com/ast-grep/ast-grep/releases/download/0.51.4/app-x86_64-unknown-linux-gnu.zip",
    ),
    "cloudflared": EntradaManifiestoHerramienta(
        id="cloudflared",
        version="2026.12.2",
        url_win_x64="https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-windows-amd64.exe",
        url_linux_x64="https://github.com/cloudflare/cloudflared/releases/download/2026.12.2/cloudflared-linux-amd64",
    ),
    "github-token-manager": EntradaManifiestoHerramienta(
        id="github-token-manager",
        version="ffc8389b",
        url_win_x64="https://github.com/Ydalgo/GitHub-Token-Manager/archive/ffc8389be2ca8fc9a743377fb47e2df2a7eb7b3d.zip",
        url_linux_x64="https://github.com/Ydalgo/GitHub-Token-Manager/archive/ffc8389be2ca8fc9a743377fb47e2df2a7eb7b3d.zip",
        sha256_win_x64="840418451a0db11b4fcebf24949bff35681f04eb21c4e641890c4832fa760171",
        sha256_linux_x64="840418451a0db11b4fcebf24949bff35681f04eb21c4e641890c4832fa760171",
    ),
}

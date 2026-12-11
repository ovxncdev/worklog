<#
.SYNOPSIS
    Deletes files that earlier Worklog milestones shipped and later ones removed.

.DESCRIPTION
    Extracting a newer ZIP over an older working copy never deletes anything,
    so files such as sampleTasks.ts can be left behind. This script deletes
    exactly the files listed in scripts\obsolete-files.txt and nothing else.

    It never deletes directories, never follows a path outside the project,
    and never touches .env files. Run it with -WhatIf first to see what it
    would do.

.EXAMPLE
    .\scripts\Remove-ObsoleteFiles.ps1 -WhatIf
    Lists the obsolete files that exist, without deleting anything.

.EXAMPLE
    .\scripts\Remove-ObsoleteFiles.ps1
    Deletes them.
#>
[CmdletBinding(SupportsShouldProcess)]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$manifestPath = Join-Path $PSScriptRoot 'obsolete-files.txt'

$relativePaths = Get-Content -LiteralPath $manifestPath |
    ForEach-Object { $_.Trim() } |
    Where-Object { $_ -ne '' -and -not $_.StartsWith('#') }

$found = 0
$removed = 0

foreach ($relativePath in $relativePaths) {
    # Refuse anything that is not a plain path inside the project.
    if ($relativePath.Contains('..') -or [System.IO.Path]::IsPathRooted($relativePath)) {
        throw "Refusing suspicious manifest entry: $relativePath"
    }

    $fullPath = Join-Path $projectRoot ($relativePath -replace '/', [System.IO.Path]::DirectorySeparatorChar)

    if (-not (Test-Path -LiteralPath $fullPath -PathType Leaf)) {
        Write-Host "absent    $relativePath"
        continue
    }

    $found++
    if ($PSCmdlet.ShouldProcess($relativePath, 'Delete obsolete file')) {
        Remove-Item -LiteralPath $fullPath -Force
        $removed++
        Write-Host "deleted   $relativePath"
    }
}

Write-Host ''
Write-Host "Manifest entries: $(@($relativePaths).Count). Found: $found. Deleted: $removed."
if ($found -gt $removed) {
    Write-Host 'Run again without -WhatIf to delete the files found.'
}

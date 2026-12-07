<#
.SYNOPSIS
    Creates .env and .env.test from .env.example with freshly generated secrets.

.DESCRIPTION
    Each secret is 32 bytes from the operating system's cryptographic random
    number generator, written as 64 hexadecimal characters.

    Existing files are never overwritten. PostgreSQL stores its password in
    the data volume the first time it starts, so regenerating .env afterwards
    would lock the application out of its own database.

.EXAMPLE
    .\scripts\New-EnvFiles.ps1
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$templatePath = Join-Path $projectRoot '.env.example'

function New-Secret {
    $bytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }
    return -join ($bytes | ForEach-Object { $_.ToString('x2') })
}

function New-EnvFile {
    param(
        [Parameter(Mandatory)] [string] $FileName,
        [Parameter(Mandatory)] [string] $DatabaseName
    )

    $targetPath = Join-Path $projectRoot $FileName
    if (Test-Path -LiteralPath $targetPath) {
        Write-Host "$FileName already exists; left unchanged."
        return
    }

    $lines = foreach ($line in Get-Content -LiteralPath $templatePath) {
        if ($line -match '^POSTGRES_PASSWORD=') { 'POSTGRES_PASSWORD=' + (New-Secret) }
        elseif ($line -match '^REDIS_PASSWORD=') { 'REDIS_PASSWORD=' + (New-Secret) }
        elseif ($line -match '^POSTGRES_DB=') { 'POSTGRES_DB=' + $DatabaseName }
        else { $line }
    }

    # UTF-8 without a byte-order mark, which Docker Compose requires.
    $encoding = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllLines($targetPath, [string[]] $lines, $encoding)
    Write-Host "Created $FileName with new random secrets."
}

New-EnvFile -FileName '.env' -DatabaseName 'worklog'
New-EnvFile -FileName '.env.test' -DatabaseName 'worklog_test'

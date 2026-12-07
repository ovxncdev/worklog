<#
.SYNOPSIS
    Creates .env and .env.test with freshly generated secrets, or adds any
    secrets that are missing from the ones you already have.

.DESCRIPTION
    Each secret is 32 bytes from the operating system's cryptographic random
    number generator, written as 64 hexadecimal characters.

    If a file does not exist, it is created from .env.example.

    If a file already exists, it is never rewritten. The script only APPENDS
    a line for each secret the file does not mention yet (for example
    JWT_SECRET after updating to a version that needs it). Existing lines,
    including your current passwords, are left exactly as they are. This
    matters because PostgreSQL stores its password in the data volume the
    first time it starts; a regenerated password would lock the application
    out of its own database.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\scripts\New-EnvFiles.ps1
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$templatePath = Join-Path $projectRoot '.env.example'

# Every variable that must hold a generated secret.
$secretNames = @('POSTGRES_PASSWORD', 'REDIS_PASSWORD', 'JWT_SECRET')

# UTF-8 without a byte-order mark, which Docker Compose requires.
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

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
        [Parameter(Mandatory)] [string] $TargetPath,
        [Parameter(Mandatory)] [string] $DatabaseName
    )

    $lines = foreach ($line in Get-Content -LiteralPath $templatePath) {
        $name = ($line -split '=', 2)[0]
        if ($secretNames -contains $name) { $name + '=' + (New-Secret) }
        elseif ($name -eq 'POSTGRES_DB') { 'POSTGRES_DB=' + $DatabaseName }
        else { $line }
    }
    [System.IO.File]::WriteAllLines($TargetPath, [string[]] $lines, $utf8NoBom)
}

function Add-MissingSecrets {
    param([Parameter(Mandatory)] [string] $TargetPath)

    $existing = @(Get-Content -LiteralPath $TargetPath)
    $added = @()
    $empty = @()

    foreach ($name in $secretNames) {
        $found = @($existing | Where-Object { $_ -match ('^' + $name + '=') })
        if ($found.Count -eq 0) {
            $added += $name
        }
        elseif ($found[0] -eq ($name + '=')) {
            $empty += $name
        }
    }

    if ($added.Count -gt 0) {
        $text = [System.IO.File]::ReadAllText($TargetPath)
        $append = ''
        if ($text.Length -gt 0 -and -not $text.EndsWith("`n")) { $append += "`n" }
        foreach ($name in $added) { $append += $name + '=' + (New-Secret) + "`n" }
        [System.IO.File]::AppendAllText($TargetPath, $append, $utf8NoBom)
    }

    return [pscustomobject]@{ Added = $added; Empty = $empty }
}

function Update-EnvFile {
    param(
        [Parameter(Mandatory)] [string] $FileName,
        [Parameter(Mandatory)] [string] $DatabaseName
    )

    $targetPath = Join-Path $projectRoot $FileName
    if (-not (Test-Path -LiteralPath $targetPath)) {
        New-EnvFile -TargetPath $targetPath -DatabaseName $DatabaseName
        Write-Host "$FileName created with new random secrets."
        return
    }

    $result = Add-MissingSecrets -TargetPath $targetPath
    if ($result.Added.Count -gt 0) {
        Write-Host "$FileName kept; appended: $($result.Added -join ', '). Existing values unchanged."
    }
    else {
        Write-Host "$FileName kept; nothing to add."
    }
    if ($result.Empty.Count -gt 0) {
        Write-Warning "$FileName has an empty value for: $($result.Empty -join ', '). Fill it in by hand; the script does not edit existing lines."
    }
}

Update-EnvFile -FileName '.env' -DatabaseName 'worklog'
Update-EnvFile -FileName '.env.test' -DatabaseName 'worklog_test'

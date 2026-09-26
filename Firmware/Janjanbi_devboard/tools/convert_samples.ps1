<#
.SYNOPSIS
    Converts audio files into the PCM / IMA ADPCM WAV samples that the Janjanbi
    littlefs filesystem can play back.

.DESCRIPTION
    The ESP32-C3 audio service reads canonical RIFF/WAVE files from LittleFS and supports
    two codecs:

      pcm     16-bit (or 8-bit) uncompressed PCM  - no decoding cost at all, best latency
      adpcm   IMA ADPCM, 4 bits per sample        - ~4x smaller, still negligible CPU

    Both are produced by this script with ffmpeg. Mono is strongly recommended: the board
    drives a single MAX98357A, stereo only doubles the flash and DMA cost.

    Output goes to data\effects\ so that 'pio run -t uploadfs' picks it up.

.EXAMPLE
    .\convert_samples.ps1 -InputDir ..\samples -Mode adpcm

.EXAMPLE
    .\convert_samples.ps1 -InputDir .\raw -Mode pcm -Rate 16000 -Bits 8
#>
[CmdletBinding()]
param(
    # Folder containing source audio (wav/mp3/ogg/flac/m4a/...).
    # Note: must not be called -Input, which is a reserved PowerShell automatic variable.
    [Parameter(Mandatory = $true)]
    [string]$InputDir,

    # Codec to encode with
    [ValidateSet('pcm', 'adpcm')]
    [string]$Mode = 'adpcm',

    # Sample rate in Hz. 22050 keeps ADPCM tiny; 16000 or 11025 sounds fine for effects.
    [int]$Rate = 22050,

    # PCM only: 8 or 16 bits per sample
    [ValidateSet(8, 16)]
    [int]$Bits = 16,

    # Encode to mono (recommended). Use -Stereo to keep two channels.
    [switch]$Stereo,

    # Normalise peaks to -1 dBFS so all effects sit at a similar loudness
    [switch]$NoNormalise,

    # Output folder, relative to the project root
    [string]$OutDir = '..\data\effects',

    # Warn when a single converted file exceeds this many bytes
    [int]$SizeWarnBytes = 262144
)

$ErrorActionPreference = 'Stop'

if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) {
    throw "ffmpeg was not found on PATH. Install it (winget install Gyan.FFmpeg) and retry."
}

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$out      = Join-Path $scriptDir $OutDir

# Resolve relative inputs against the current directory first, then the script directory.
# (Split-Path -IsAbsolute is PowerShell 6+, so avoid it for 5.1 compatibility.)
if (Test-Path -LiteralPath $InputDir) {
    $srcIn = (Resolve-Path -LiteralPath $InputDir).Path
} else {
    $srcIn = Join-Path $scriptDir $InputDir
}

if (-not (Test-Path -LiteralPath $srcIn)) { throw "Input folder not found: $srcIn" }
New-Item -ItemType Directory -Force -Path $out | Out-Null

$channels = if ($Stereo) { 2 } else { 1 }
$codec    = if ($Mode -eq 'adpcm') { 'adpcm_ima_wav' } elseif ($Bits -eq 8) { 'pcm_u8' } else { 'pcm_s16le' }

Write-Host "Codec:    $codec"
Write-Host "Rate:     $Rate Hz"
Write-Host "Channels: $channels"
Write-Host "Output:   $out"
Write-Host ''

$files = Get-ChildItem -LiteralPath $srcIn -File |
    Where-Object { $_.Extension -match '^\.(wav|mp3|ogg|oga|flac|m4a|aac|opus|aiff?)$' }

if (-not $files) { throw "No audio files found in $srcIn" }

$filterArgs = @()
if (-not $NoNormalise) { $filterArgs = @('-af', 'loudnorm=I=-16:TP=-1.5:LRA=11') }

$total = 0
foreach ($file in $files) {
    $target = Join-Path $out ($file.BaseName + '.wav')

    $ffArgs = @('-hide_banner', '-loglevel', 'error', '-y',
                '-i', $file.FullName) + $filterArgs + @(
                '-ac', $channels,
                '-ar', $Rate,
                '-c:a', $codec,
                '-rf64', 'never',
                $target)

    & ffmpeg @ffArgs
    if ($LASTEXITCODE -ne 0) { throw "ffmpeg failed on $($file.Name)" }

    $size = (Get-Item -LiteralPath $target).Length
    $total += $size
    $flag = if ($size -gt $SizeWarnBytes) { '  <-- LARGE, consider lower -Rate' } else { '' }
    Write-Host ("{0,-32} {1,8:N0} bytes{2}" -f $file.BaseName, $size, $flag)
}

Write-Host ''
Write-Host ("Total: {0:N0} bytes across {1} file(s)" -f $total, $files.Count)
Write-Host "LittleFS partition is 1088 KB (1114112 bytes)."
Write-Host ''
Write-Host "Now upload with:  pio run -t uploadfs"

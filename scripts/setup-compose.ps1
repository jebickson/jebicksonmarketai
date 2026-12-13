$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$path = Join-Path $root '.env'
if (Test-Path -LiteralPath $path) {
    Write-Output 'The existing .env was kept.'
    exit 0
}
function New-LocalSecret {
    $bytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    return ([BitConverter]::ToString($bytes) -replace '-', '').ToLowerInvariant()
}
$lines = @('POSTGRES_PASSWORD=' + (New-LocalSecret)), @('DEMO_SECRET=' + (New-LocalSecret))
[IO.File]::WriteAllLines($path, [string[]]$lines)
Write-Output 'Created .env for Docker Compose.'


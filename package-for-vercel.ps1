param(
    [string]$Output = "..\careerproof-vercel.zip"
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$outputPath = [System.IO.Path]::GetFullPath((Join-Path $root $Output))
$staging = Join-Path ([System.IO.Path]::GetTempPath()) ("careerproof-vercel-" + [guid]::NewGuid().ToString("N"))

New-Item -ItemType Directory -Path $staging | Out-Null

try {
    $excludedDirectories = @(
        ".git", ".vercel", "node_modules", "dist", ".venv", "venv",
        "__pycache__", ".pytest_cache"
    )
    $excludedFiles = @(
        ".env", ".env.local", ".env.development", ".env.production",
        ".env.test", "*.zip"
    )

    Get-ChildItem -LiteralPath $root -Force | ForEach-Object {
        $name = $_.Name
        $exclude = $excludedDirectories -contains $name
        $excludedFile = $false
        foreach ($pattern in $excludedFiles) {
            if ($name -like $pattern) {
                $excludedFile = $true
                break
            }
        }
        if (-not $exclude -and -not $excludedFile) {
            Copy-Item -LiteralPath $_.FullName -Destination $staging -Recurse -Force
        }
    }

    $excludedFolders = Get-ChildItem -LiteralPath $staging -Recurse -Directory -Force |
        Where-Object { $excludedDirectories -contains $_.Name } |
        Sort-Object { $_.FullName.Length } -Descending
    foreach ($folder in $excludedFolders) {
        if (Test-Path -LiteralPath $folder.FullName) {
            Remove-Item -LiteralPath $folder.FullName -Recurse -Force
        }
    }

    $outputDirectory = Split-Path -Parent $outputPath
    if (-not (Test-Path -LiteralPath $outputDirectory)) {
        New-Item -ItemType Directory -Path $outputDirectory | Out-Null
    }
    if (Test-Path -LiteralPath $outputPath) {
        Remove-Item -LiteralPath $outputPath -Force
    }

    Compress-Archive -Path (Join-Path $staging "*") -DestinationPath $outputPath -CompressionLevel Optimal
    Write-Host "Vercel package created: $outputPath"
    Write-Host "Unzip it, then deploy the extracted project folder with: npx vercel deploy --prod"
}
finally {
    if (Test-Path -LiteralPath $staging) {
        Remove-Item -LiteralPath $staging -Recurse -Force
    }
}

[CmdletBinding()]
param(
    [string]$Version = "2.2.0",
    [string]$Destination = ".tools/k6",
    [int]$StallSeconds = 20,
    [int]$SlowWindowSeconds = 8,
    [long]$MinimumBytesPerSecond = 262144
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

function Format-ByteRate {
    param([double]$BytesPerSecond)
    if ($BytesPerSecond -ge 1MB) { return ("{0:N2} MiB/s" -f ($BytesPerSecond / 1MB)) }
    if ($BytesPerSecond -ge 1KB) { return ("{0:N1} KiB/s" -f ($BytesPerSecond / 1KB)) }
    return ("{0:N0} B/s" -f $BytesPerSecond)
}

function Get-OfficialChecksum {
    param(
        [System.Net.Http.HttpClient]$Client,
        [string]$ReleaseVersion,
        [string]$AssetName
    )
    $checksumUri = "https://github.com/grafana/k6/releases/download/v$ReleaseVersion/k6-v$ReleaseVersion-checksums.txt"
    Write-Host "获取官方 SHA-256 清单: $checksumUri"
    $content = $Client.GetStringAsync($checksumUri).GetAwaiter().GetResult()
    foreach ($line in $content -split "`r?`n") {
        if ($line -match "^([0-9a-fA-F]{64})\s+\*?$([regex]::Escape($AssetName))$") {
            return $Matches[1].ToLowerInvariant()
        }
    }
    throw "官方校验清单中未找到 $AssetName"
}

function Invoke-ProgressDownload {
    param(
        [System.Net.Http.HttpClient]$Client,
        [string]$Uri,
        [string]$OutputPath,
        [string]$SourceName
    )
    $response = $null
    $inputStream = $null
    $outputStream = $null
    try {
        Write-Host "尝试下载源 [$SourceName]: $Uri"
        $response = $Client.GetAsync(
            $Uri,
            [System.Net.Http.HttpCompletionOption]::ResponseHeadersRead
        ).GetAwaiter().GetResult()
        $response.EnsureSuccessStatusCode() | Out-Null
        $total = $response.Content.Headers.ContentLength
        $inputStream = $response.Content.ReadAsStreamAsync().GetAwaiter().GetResult()
        $outputStream = [System.IO.File]::Open(
            $OutputPath,
            [System.IO.FileMode]::Create,
            [System.IO.FileAccess]::Write,
            [System.IO.FileShare]::None
        )

        $buffer = [byte[]]::new(262144)
        $downloaded = 0L
        $started = [System.Diagnostics.Stopwatch]::StartNew()
        $windowStarted = [System.Diagnostics.Stopwatch]::StartNew()
        $windowBytes = 0L
        while ($true) {
            $readCancellation = [System.Threading.CancellationTokenSource]::new(
                [TimeSpan]::FromSeconds($StallSeconds)
            )
            try {
                $read = $inputStream.ReadAsync(
                    $buffer,
                    0,
                    $buffer.Length,
                    $readCancellation.Token
                ).GetAwaiter().GetResult()
            }
            catch [System.OperationCanceledException] {
                throw "下载连续 $StallSeconds 秒无数据"
            }
            finally {
                $readCancellation.Dispose()
            }
            if ($read -eq 0) { break }
            $outputStream.Write($buffer, 0, $read)
            $downloaded += $read
            $windowBytes += $read

            $elapsed = [Math]::Max($started.Elapsed.TotalSeconds, 0.001)
            $averageRate = $downloaded / $elapsed
            if ($null -ne $total -and $total -gt 0) {
                $percent = [Math]::Min(100, 100 * $downloaded / $total)
                $status = "{0:N1}/{1:N1} MiB  {2}" -f (
                    $downloaded / 1MB
                ), ($total / 1MB), (Format-ByteRate $averageRate)
                Write-Progress -Activity "下载 k6 v$Version [$SourceName]" -Status $status -PercentComplete $percent
            }
            else {
                Write-Progress -Activity "下载 k6 v$Version [$SourceName]" `
                    -Status ("{0:N1} MiB  {1}" -f ($downloaded / 1MB), (Format-ByteRate $averageRate))
            }

            if ($windowStarted.Elapsed.TotalSeconds -ge $SlowWindowSeconds) {
                $windowRate = $windowBytes / $windowStarted.Elapsed.TotalSeconds
                if ($started.Elapsed.TotalSeconds -ge $SlowWindowSeconds -and $windowRate -lt $MinimumBytesPerSecond) {
                    throw "最近 $SlowWindowSeconds 秒速度仅 $(Format-ByteRate $windowRate)，低于切源阈值 $(Format-ByteRate $MinimumBytesPerSecond)"
                }
                $windowStarted.Restart()
                $windowBytes = 0L
            }
        }
        $outputStream.Flush()
        Write-Progress -Activity "下载 k6 v$Version [$SourceName]" -Completed
        Write-Host "下载完成 [$SourceName]: $([Math]::Round($downloaded / 1MB, 2)) MiB，平均 $(Format-ByteRate ($downloaded / [Math]::Max($started.Elapsed.TotalSeconds, 0.001)))"
    }
    finally {
        if ($null -ne $outputStream) { $outputStream.Dispose() }
        if ($null -ne $inputStream) { $inputStream.Dispose() }
        if ($null -ne $response) { $response.Dispose() }
    }
}

if ($Version -notmatch "^\d+\.\d+\.\d+$") {
    throw "Version 必须是纯数字语义版本，例如 2.2.0"
}
if ($StallSeconds -lt 5 -or $SlowWindowSeconds -lt 5 -or $MinimumBytesPerSecond -lt 1) {
    throw "下载监测阈值不合理"
}

$workspaceRoot = (Resolve-Path -LiteralPath ".").Path
$destinationRoot = [System.IO.Path]::GetFullPath((Join-Path $workspaceRoot $Destination))
$relativeDestination = [System.IO.Path]::GetRelativePath($workspaceRoot, $destinationRoot)
if (
    [System.IO.Path]::IsPathRooted($relativeDestination) -or
    $relativeDestination -eq ".." -or
    $relativeDestination.StartsWith("..$([System.IO.Path]::DirectorySeparatorChar)")
) {
    throw "Destination 必须位于当前工作区内"
}
[System.IO.Directory]::CreateDirectory($destinationRoot) | Out-Null

$assetName = "k6-v$Version-windows-amd64.zip"
$archivePath = Join-Path $destinationRoot $assetName
$partialPath = "$archivePath.part"
$versionDirectory = Join-Path $destinationRoot "v$Version"
$executablePath = Join-Path $versionDirectory "k6-v$Version-windows-amd64/k6.exe"

if (Test-Path -LiteralPath $executablePath) {
    $installedVersion = & $executablePath version
    Write-Host "已存在可用 k6: $installedVersion"
    Write-Output $executablePath
    exit 0
}

Add-Type -AssemblyName System.Net.Http
$handler = [System.Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $true
$handler.AutomaticDecompression = [System.Net.DecompressionMethods]::All
$client = [System.Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromMinutes(15)
$client.DefaultRequestHeaders.UserAgent.ParseAdd("property-capacity-k6-downloader/1.0")

try {
    $expectedChecksum = Get-OfficialChecksum -Client $client -ReleaseVersion $Version -AssetName $assetName
    $sources = @(
        [pscustomobject]@{
            Name = "GitHub 官方"
            Uri = "https://github.com/grafana/k6/releases/download/v$Version/$assetName"
        },
        [pscustomobject]@{
            Name = "SourceForge 镜像"
            Uri = "https://sourceforge.net/projects/k6-grafana.mirror/files/v$Version/$assetName/download"
        }
    )

    $errors = [System.Collections.Generic.List[string]]::new()
    $downloaded = $false
    foreach ($source in $sources) {
        if (Test-Path -LiteralPath $partialPath) {
            Remove-Item -LiteralPath $partialPath -Force
        }
        try {
            Invoke-ProgressDownload -Client $client -Uri $source.Uri -OutputPath $partialPath -SourceName $source.Name
            $actualChecksum = (Get-FileHash -LiteralPath $partialPath -Algorithm SHA256).Hash.ToLowerInvariant()
            if ($actualChecksum -ne $expectedChecksum) {
                throw "SHA-256 不匹配（期望 $expectedChecksum，实际 $actualChecksum）"
            }
            Move-Item -LiteralPath $partialPath -Destination $archivePath -Force
            Write-Host "SHA-256 校验通过: $actualChecksum"
            $downloaded = $true
            break
        }
        catch {
            $errors.Add("$($source.Name): $($_.Exception.Message)")
            Write-Warning "下载源失败或过慢，自动切换：$($source.Name)"
        }
    }
    if (-not $downloaded) {
        throw "所有下载源均失败：$($errors -join ' | ')"
    }

    [System.IO.Directory]::CreateDirectory($versionDirectory) | Out-Null
    Expand-Archive -LiteralPath $archivePath -DestinationPath $versionDirectory -Force
    if (-not (Test-Path -LiteralPath $executablePath -PathType Leaf)) {
        throw "解压完成但未找到 k6.exe"
    }
    $verifiedVersion = & $executablePath version
    if ($LASTEXITCODE -ne 0 -or $verifiedVersion -notmatch "v?$([regex]::Escape($Version))") {
        throw "k6.exe 版本核验失败: $verifiedVersion"
    }
    Write-Host "k6 下载与校验完成: $verifiedVersion"
    Write-Output $executablePath
}
finally {
    $client.Dispose()
    $handler.Dispose()
    if (Test-Path -LiteralPath $partialPath) {
        Remove-Item -LiteralPath $partialPath -Force
    }
}

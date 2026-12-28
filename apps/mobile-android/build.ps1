#requires -Version 5.1
<#
构建智游中国安卓调试安装包。

前置：
  1. 项目根已执行 npm run build:client（生成 apps/client/dist/build/h5）
  2. 已安装 JDK 21 和 Android SDK（platform android-35、build-tools 35.0.0）

用法：
  powershell -ExecutionPolicy Bypass -File apps\mobile-android\build.ps1
输出：
  release\智游中国-android.apk
#>
param(
    [string]$SdkRoot = 'C:\Users\Public\zhiguo-tour\android-sdk',
    [string]$JdkBin = 'C:\Program Files\Zulu\zulu-21\bin',
    [string]$Output = '',
    [string]$WorkDir = 'C:\temp\android-build\work'
)

$ErrorActionPreference = 'Continue'
$projectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not $Output) { $Output = Join-Path $projectRoot 'release\智游中国-android.apk' }
$sourceDir = $PSScriptRoot
$h5Dir = Join-Path $projectRoot 'apps\client\dist\build\h5'
$buildTools = Join-Path $SdkRoot 'build-tools\35.0.0'
$platformJar = Join-Path $SdkRoot 'platforms\android-35\android.jar'
$aapt2 = Join-Path $buildTools 'aapt2.exe'
$zipalign = Join-Path $buildTools 'zipalign.exe'
$d8 = Join-Path $buildTools 'd8.bat'
$apksigner = Join-Path $buildTools 'apksigner.bat'
$javac = Join-Path $JdkBin 'javac.exe'
$keytool = Join-Path $JdkBin 'keytool.exe'
$keystore = Join-Path $sourceDir 'debug.keystore'
$env:JAVA_HOME = Split-Path -Parent $JdkBin
$env:PATH = "$JdkBin;$buildTools;$env:PATH"

foreach ($required in @($h5Dir, $platformJar, $aapt2, $zipalign, $d8, $apksigner, $javac, $keytool)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "缺少构建前置：$required"
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $h5Dir 'index.html'))) {
    throw "尚未找到 H5 构建产物，请先在项目根执行 npm run build:client"
}

if (Test-Path -LiteralPath $WorkDir) { Remove-Item -LiteralPath $WorkDir -Recurse -Force }
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null
$assetsDir = Join-Path $WorkDir 'assets'
$genDir = Join-Path $WorkDir 'gen'
$classesDir = Join-Path $WorkDir 'classes'
$dexDir = Join-Path $WorkDir 'dex'
$srcCopy = Join-Path $WorkDir 'src'
foreach ($dir in @($assetsDir, $genDir, $classesDir, $dexDir, $srcCopy, (Join-Path $srcCopy 'com\zhiguo\tour'))) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
}
Copy-Item -Path (Join-Path $h5Dir '*') -Destination $assetsDir -Recurse -Force
Copy-Item -LiteralPath (Join-Path $sourceDir 'src\com\zhiguo\tour\MainActivity.java') -Destination (Join-Path $srcCopy 'com\zhiguo\tour\MainActivity.java') -Force
# aapt2 的 Windows 可执行文件对部分中文路径支持不稳定，统一在 ASCII 暂存目录编译。
$resCopy = Join-Path $WorkDir 'res'
Copy-Item -LiteralPath (Join-Path $sourceDir 'res') -Destination $resCopy -Recurse -Force
$manifestCopy = Join-Path $WorkDir 'AndroidManifest.xml'
Copy-Item -LiteralPath (Join-Path $sourceDir 'AndroidManifest.xml') -Destination $manifestCopy -Force

Write-Host '[1/6] 编译资源'
$compiledRes = Join-Path $WorkDir 'compiled-res.zip'
& $aapt2 compile --dir $resCopy -o $compiledRes
if ($LASTEXITCODE -ne 0) { throw 'aapt2 compile 失败' }

Write-Host '[2/6] 链接资源与 H5 assets'
$unsignedApk = Join-Path $WorkDir 'app-unsigned.apk'
& $aapt2 link `
    -o $unsignedApk `
    -I $platformJar `
    --manifest $manifestCopy `
    -R $compiledRes `
    --java $genDir `
    --auto-add-overlay `
    -A $assetsDir `
    --min-sdk-version 26 `
    --target-sdk-version 34 `
    --version-code 1 `
    --version-name '1.0.0'
if ($LASTEXITCODE -ne 0) { throw 'aapt2 link 失败' }

Write-Host '[3/6] 编译 Java'
$javaFiles = @(
    (Join-Path $srcCopy 'com\zhiguo\tour\MainActivity.java'),
    (Join-Path $genDir 'com\zhiguo\tour\R.java')
)
& $javac -encoding UTF-8 -source 8 -target 8 -Xlint:-options -bootclasspath $platformJar -d $classesDir @javaFiles
if ($LASTEXITCODE -ne 0) { throw 'javac 失败' }

Write-Host '[4/6] 转换 DEX 并打入 APK'
$classFiles = @(Get-ChildItem -LiteralPath $classesDir -Recurse -Filter '*.class' | ForEach-Object { $_.FullName })
& $d8 --lib $platformJar --min-api 26 --output $dexDir @classFiles
if ($LASTEXITCODE -ne 0) { throw 'd8 失败' }
$dexFile = Join-Path $dexDir 'classes.dex'
if (-not (Test-Path -LiteralPath $dexFile)) { throw '未生成 classes.dex' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::Open($unsignedApk, 'Update')
try {
    $oldEntry = $archive.GetEntry('classes.dex')
    if ($oldEntry) { $oldEntry.Delete() }
    $entry = $archive.CreateEntry('classes.dex', [System.IO.Compression.CompressionLevel]::Optimal)
    $inputStream = [System.IO.File]::OpenRead($dexFile)
    $outputStream = $entry.Open()
    try { $inputStream.CopyTo($outputStream) } finally { $outputStream.Dispose(); $inputStream.Dispose() }
} finally {
    $archive.Dispose()
}

Write-Host '[5/6] 对齐与签名'
$alignedApk = Join-Path $WorkDir 'app-aligned.apk'
& $zipalign -f -p 4 $unsignedApk $alignedApk
if ($LASTEXITCODE -ne 0) { throw 'zipalign 失败' }
if (-not (Test-Path -LiteralPath $keystore)) {
    & $keytool -genkeypair -v `
        -keystore $keystore `
        -storepass android `
        -keypass android `
        -alias androiddebugkey `
        -keyalg RSA `
        -keysize 2048 `
        -validity 10000 `
        -storetype PKCS12 `
        -dname 'CN=Android Debug,O=Android,C=US' `
        -noprompt
    if ($LASTEXITCODE -ne 0) { throw 'keytool 生成调试密钥失败' }
}
$outDir = Split-Path -Parent $Output
if (-not (Test-Path -LiteralPath $outDir)) { New-Item -ItemType Directory -Force -Path $outDir | Out-Null }
if (Test-Path -LiteralPath $Output) { Remove-Item -LiteralPath $Output -Force }
& $apksigner sign `
    --ks $keystore `
    --ks-key-alias androiddebugkey `
    --ks-pass pass:android `
    --key-pass pass:android `
    --in $alignedApk `
    --out $Output
if ($LASTEXITCODE -ne 0) { throw 'apksigner sign 失败' }

Write-Host '[6/6] 验证签名与产物'
& $apksigner verify --verbose --print-certs $Output
if ($LASTEXITCODE -ne 0) { throw 'APK 签名验证失败' }
Get-Item -LiteralPath $Output | Select-Object FullName, Length, LastWriteTime

$ErrorActionPreference = 'Stop'
$sdk = Join-Path $env:LOCALAPPDATA 'Android\Sdk'
$adb = Join-Path $sdk 'platform-tools\adb.exe'
$apk = Join-Path (Split-Path $PSScriptRoot -Parent) 'android\app\build\outputs\apk\debug\ULTRON-2.8.3.apk'
$deviceLine = & $adb devices | Select-String '^(emulator-\d+)\s+device' | Select-Object -First 1
if (-not $deviceLine) {
    $argsList = @('-avd','ULTRON_Teste','-no-snapshot','-gpu','swiftshader','-memory','2048')
    if (-not (Get-CimInstance Win32_ComputerSystem).HypervisorPresent) { throw 'Ative SVM/AMD-V na BIOS e a Plataforma do Hipervisor do Windows; reinicie o computador.' }
    Start-Process -FilePath "$sdk\emulator\emulator.exe" -ArgumentList $argsList
}
Write-Host 'Aguardando Android iniciar (ate 12 minutos)...'
$deadline = (Get-Date).AddMinutes(12)
$boot = ''
do {
    $deviceLine = & $adb devices | Select-String '^(emulator-\d+)\s+device' | Select-Object -First 1
    if ($deviceLine) {
        $serial = $deviceLine.Matches[0].Groups[1].Value
        $boot = & $adb -s $serial shell getprop sys.boot_completed 2>$null
    }
    if ($boot -eq '1') { break }
    Start-Sleep -Seconds 5
} while ((Get-Date) -lt $deadline)
if ($boot -ne '1') { throw 'Android nao iniciou. Ative SVM/AMD-V na BIOS e configure a Plataforma do Hipervisor do Windows.' }
& $adb -s $serial install -r $apk
if ($LASTEXITCODE -ne 0) { throw 'A instalacao do APK falhou.' }
& $adb -s $serial shell am start -n br.com.jonesmoraes.ultron/.MainActivity


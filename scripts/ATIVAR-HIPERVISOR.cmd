@echo off
powershell -NoProfile -Command "Start-Process dism.exe -Verb RunAs -ArgumentList '/Online /Enable-Feature /FeatureName:HypervisorPlatform /All /NoRestart' -Wait"
echo Reinicie o computador depois de ativar SVM na BIOS.
pause

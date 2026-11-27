#requires -RunAsAdministrator
[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('Add', 'Status', 'Remove')]
    [string]$Action = 'Add'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$RulePrefix = 'ULTRON - Loopback TCP'
$Ports = [ordered]@{
    'HTTP'   = 13000
    'Eventos' = 18765
    'Live'   = 18766
}

function Get-UltronRules {
    Get-NetFirewallRule -DisplayName "$RulePrefix *" -ErrorAction SilentlyContinue |
        Sort-Object DisplayName
}

function Test-Administrator {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = [Security.Principal.WindowsPrincipal]::new($identity)
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-Administrator)) {
    throw 'Execute este script em um PowerShell como Administrador.'
}

switch ($Action) {
    'Status' {
        $rules = Get-UltronRules
        if (-not $rules) {
            Write-Output 'Nenhuma regra do Firewall do ULTRON foi encontrada.'
            exit 0
        }

        $rules |
            Get-NetFirewallPortFilter |
            Select-Object InstanceID, Protocol, LocalPort, RemoteAddress
        $rules |
            Select-Object DisplayName, Enabled, Direction, Action, Profile
        exit 0
    }

    'Remove' {
        $rules = Get-UltronRules
        if (-not $rules) {
            Write-Output 'Nenhuma regra do Firewall do ULTRON para remover.'
            exit 0
        }

        foreach ($rule in $rules) {
            if ($PSCmdlet.ShouldProcess($rule.DisplayName, 'Remover regra do Firewall')) {
                Remove-NetFirewallRule -Name $rule.Name
                Write-Output "Removida: $($rule.DisplayName)"
            }
        }
        exit 0
    }

    'Add' {
        foreach ($entry in $Ports.GetEnumerator()) {
            $displayName = "$RulePrefix $($entry.Key) $($entry.Value)"
            $ruleName = 'ULTRON_Loopback_TCP_' + $entry.Value
            $existing = Get-NetFirewallRule -Name $ruleName -ErrorAction SilentlyContinue

            if ($existing) {
                if ($PSCmdlet.ShouldProcess($displayName, 'Atualizar regra do Firewall')) {
                    Set-NetFirewallRule -Name $ruleName `
                        -DisplayName $displayName `
                        -Enabled True `
                        -Profile Private `
                        -Direction Inbound `
                        -Action Allow
                    Set-NetFirewallPortFilter -AssociatedNetFirewallRule $existing `
                        -Protocol TCP `
                        -LocalPort $entry.Value `
                        -RemoteAddress '127.0.0.1,::1'
                    Write-Output "Atualizada: $displayName"
                }
                continue
            }

            if ($PSCmdlet.ShouldProcess($displayName, 'Criar regra do Firewall')) {
                New-NetFirewallRule `
                    -Name $ruleName `
                    -DisplayName $displayName `
                    -Description 'Permite somente o acesso local do ULTRON nesta porta TCP.' `
                    -Direction Inbound `
                    -Action Allow `
                    -Enabled True `
                    -Profile Private `
                    -Protocol TCP `
                    -LocalPort $entry.Value `
                    -RemoteAddress '127.0.0.1,::1' | Out-Null
                Write-Output "Criada: $displayName"
            }
        }

        Write-Output ''
        Write-Output 'Regras aplicadas somente ao perfil Privado e ao loopback local.'
        Write-Output 'Para conferir: .\scripts\Configurar-Firewall-ULTRON.ps1 -Action Status'
        Write-Output 'Para remover:  .\scripts\Configurar-Firewall-ULTRON.ps1 -Action Remove'
    }
}

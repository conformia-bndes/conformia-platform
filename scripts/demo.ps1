<#
.SYNOPSIS
    Tarefas da demonstracao Conform.IA no Windows (equivalentes aos alvos do Makefile, sem make).

.DESCRIPTION
    Opera somente o projeto Compose "conformia-demo", com os arquivos base e o override isolado
    (infra/docker-compose.demo-isolated.yml). Nenhuma tarefa remove volumes: "down" nao usa -v.

.PARAMETER Task
    prepare  gera/atualiza o .env e os analistas da demo (scripts/demo_env.py)
    samples  regenera os PDFs com datas relativas (docs/samples)
    up       prepare + sobe a stack e espera ficar saudavel
    check    preflight: Docker, portas, .env e prontidao (codigos 0, 1 e 2)
    smoke    teste de fumaca dentro do container backend
    logs     acompanha os logs da stack demo
    ps       lista os conteineres da stack demo
    down     encerra a stack demo preservando os volumes

.EXAMPLE
    pwsh -NoProfile -File scripts/demo.ps1 -Task check
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [ValidateSet('prepare', 'samples', 'up', 'check', 'smoke', 'logs', 'ps', 'down')]
    [string]$Task
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

$ComposeBase = @(
    'compose', '--env-file', '.env', '-p', 'conformia-demo',
    '-f', 'infra/docker-compose.yml', '-f', 'infra/docker-compose.demo-isolated.yml'
)

function Invoke-Native {
    param(
        [Parameter(Mandatory)][string]$File,
        [string[]]$Arguments = @()
    )
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
}

function Invoke-Python {
    param([string[]]$Arguments)
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        Invoke-Native -File 'uv' -Arguments (@('run', '--frozen', 'python') + $Arguments)
    }
    elseif (Get-Command python -ErrorAction SilentlyContinue) {
        Invoke-Native -File 'python' -Arguments $Arguments
    }
    else {
        throw 'Python nao encontrado: instale uv ou Python 3.11 ou superior.'
    }
}

function Invoke-Compose {
    param([string[]]$Arguments)
    Invoke-Native -File 'docker' -Arguments ($ComposeBase + $Arguments)
}

function Invoke-Prepare {
    Invoke-Python -Arguments @('scripts/demo_env.py')
    Invoke-Python -Arguments @('backend/scripts/smoke_test.py', '--setup-env', '.env')
}

switch ($Task) {
    'prepare' {
        Invoke-Prepare
    }
    'samples' {
        Invoke-Python -Arguments @('backend/scripts/generate_demo_samples.py', '--relative-only')
    }
    'up' {
        Invoke-Prepare
        Invoke-Compose -Arguments @('up', '-d', '--build', '--wait', '--wait-timeout', '300')
        Write-Host 'Frontend:  http://localhost:5173'
        Write-Host 'API docs:  http://localhost:8000/docs'
        Write-Host 'Preflight: pwsh -NoProfile -File scripts/demo.ps1 -Task check'
    }
    'check' {
        Invoke-Python -Arguments @('scripts/demo_preflight.py')
    }
    'smoke' {
        Invoke-Compose -Arguments @('exec', '-T', 'backend', 'python', 'scripts/smoke_test.py')
    }
    'logs' {
        Invoke-Compose -Arguments @('logs', '-f', '--tail', '200')
    }
    'ps' {
        Invoke-Compose -Arguments @('ps')
    }
    'down' {
        Invoke-Compose -Arguments @('down', '--remove-orphans')
    }
}

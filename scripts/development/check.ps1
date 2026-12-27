#Requires -Version 7.0
[CmdletBinding()]
param(
    [string]$PythonExecutable,
    [ValidateSet('Docs','Quick','Backend','Frontend','Integration','Browser','Full','Local','Infra')]
    [string]$Mode = 'Local',
    [string]$BaseRef,
    [switch]$DisposablePostgres,
    [switch]$UseBuiltImage,
    [switch]$LocalBrowser
)
$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (!$PythonExecutable) {
    $venv = Join-Path $repoRoot $(if ($IsWindows) {'.venv-harness/Scripts/python.exe'} else {'.venv-harness/bin/python'})
    $PythonExecutable = if (Test-Path $venv) {$venv} else {'python'}
}
$python = (Get-Command $PythonExecutable -CommandType Application | Select-Object -First 1).Source
$report = Join-Path $repoRoot 'artifacts/harness'
if ($LocalBrowser -and ($Mode -ne 'Browser' -or $UseBuiltImage)) {throw '-LocalBrowser requires Browser without -UseBuiltImage'}
$needsPg = $Mode -in 'Full','Integration'
if ($needsPg -and (!$DisposablePostgres -or !$env:TEST_POSTGRES_URL)) {
    throw 'Supply TEST_POSTGRES_URL for an empty local cloudbox_qa and -DisposablePostgres. Its tables will be reset.'
}
$qa = @{
    DATABASE_URL='sqlite://'; BASE_URL='http://testserver'; SECRET_KEY='cloudbox-local-test-only'
    STORAGE_BACKEND='local'; S3_BUCKET=$null; AWS_EC2_METADATA_DISABLED='true'
    STORAGE_ROOT=Join-Path ([IO.Path]::GetTempPath()) ('cloudbox-check-' + [guid]::NewGuid().ToString('N'))
    ADMIN_EMAIL=$null; ADMIN_PASSWORD=$null; SMTP_HOST=$null; SMTP_USER=$null; SMTP_PASSWORD=$null
    VNPAY_TMN_CODE=$null; VNPAY_HASH_SECRET=$null; VNPAY_PAY_URL=$null; PYTEST_ADDOPTS=$null
    VNPAY_PREVIOUS_TMN_CODE=$null; VNPAY_PREVIOUS_HASH_SECRET=$null; VNPAY_PREVIOUS_LAST_ORDER_ID=$null
    TEST_POSTGRES_URL=$null; CLOUDBOX_DISPOSABLE_PG=$null; PYTHONUTF8='1'
}
$previous = @{}
function Invoke-CloudStep([string]$Label,[string]$Exe,[string[]]$Arguments) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    Write-Host "CloudBox | $Label"
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) {throw "$Label failed (exit $LASTEXITCODE)"}
    Write-Host ("{0} OK ({1:N1}s)" -f $Label,$clock.Elapsed.TotalSeconds)
}
function Invoke-CloudTests([string]$Name,[string[]]$Selection) {
    [void][IO.Directory]::CreateDirectory($report)
    $xmlFile = Join-Path $report "$Name.xml"
    $testTemp = Join-Path ([IO.Path]::GetTempPath()) ('cloudbox-pytest-' + [guid]::NewGuid().ToString('N'))
    try {
        Invoke-CloudStep $Name $python (@('-m','pytest','-q','-p','no:cacheprovider','--tb=short',"--basetemp=$testTemp","--junitxml=$xmlFile") + $Selection)
    } finally {
        if ([IO.Directory]::Exists($testTemp)) {
            [IO.Directory]::Delete($testTemp, $true)
        }
    }
    $suite = ([xml](Get-Content -LiteralPath $xmlFile -Raw)).testsuites.testsuite
    if ([int]$suite.tests -le [int]$suite.skipped) {throw "No executed tests in $Name"}
    if ($Name -in 'postgres','infra' -and [int]$suite.skipped) {throw "Unexpected skips in $Name"}
    if ($Name -eq 'postgres') {
        $cases = @($suite.testcase.name)
        if ($cases.Count -lt 11 -or 'test_pg_concurrent_s3_uploads_obey_shared_pool' -notin $cases) {
            throw 'PostgreSQL suite lost coverage. Check pg fixtures and S3 concurrency.'
        }
    }
    Write-Host "$Name total $($suite.tests), skipped $($suite.skipped)"
}
function Test-CloudDocs {
    Invoke-CloudStep 'Documentation' $python @('scripts/development/check_context.py')
    Invoke-CloudStep 'Whitespace' git @('diff','--check','HEAD')
    if ($BaseRef) {Invoke-CloudStep 'Committed whitespace' git @('diff','--check',"$BaseRef...HEAD")}
}
function Test-CloudFrontend([switch]$Fast) {
    $tool='scripts/development/lint'
    $eslint="$tool/node_modules/eslint/bin/eslint.js"
    if (!$Fast -or !(Test-Path $eslint)) {
        Invoke-CloudStep 'ESLint install' pnpm @('--dir',$tool,'install','--frozen-lockfile','--ignore-scripts')
    }
    Invoke-CloudStep 'ESLint' node @($eslint,'--config',"$tool/eslint.config.mjs",'apps/portal/frontend/src','apps/portal/frontend/tests','apps/portal/frontend/vite.config.ts')
    Push-Location apps/portal/frontend
    try {
        if (!$Fast -or !(Test-Path 'node_modules/typescript')) {
            Invoke-CloudStep 'Frontend install' pnpm @('install','--frozen-lockfile','--ignore-scripts')
        }
        if ($Fast) {Invoke-CloudStep 'TypeScript' pnpm @('check')}
        Invoke-CloudStep 'Frontend tests' node @('--test')
        Invoke-CloudStep 'Direct resume' node @('tests/direct-resume.mjs')
        if (!$Fast) {Invoke-CloudStep 'TypeScript and build' pnpm @('build')}
    } finally {Pop-Location}
}
try {
    Push-Location $repoRoot
    foreach ($key in $qa.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key,'Process')
        [Environment]::SetEnvironmentVariable($key,$qa[$key],'Process')
    }
    Invoke-CloudStep 'Tracked credentials' $python @('scripts/development/check_secrets.py')
    $changes = @()
    if ($Mode -eq 'Quick') {
        $changes = @(git diff --name-only HEAD)
        if ($LASTEXITCODE) {throw 'Cannot read Git diff'}
        $changes += @(git ls-files --others --exclude-standard)
        if ($LASTEXITCODE) {throw 'Cannot read untracked files'}
        if ($BaseRef) {
            $changes += @(git diff --name-only "$BaseRef...HEAD")
            if ($LASTEXITCODE) {throw 'Invalid base ref'}
        }
    }
    $quick = $Mode -eq 'Quick'
    if ($Mode -in 'Docs','Local','Full','Quick') {Test-CloudDocs}
    $code = $changes | Where-Object {$_ -notmatch '\.md$'}
    $wide = $quick -and ($code -match '^(scripts/|\.github/|ruff\.toml|apps/portal/Dockerfile|docker-compose|\.githooks/)')
    $backend = $Mode -in 'Backend','Local','Full'
    $infra = $Mode -in 'Infra','Full','Local' -or $wide -or ($quick -and ($code -match '^infrastructure/'))
    $smoke = $quick -and ($wide -or ($code -match '^apps/portal/backend/'))
    if ($backend -or $infra -or $smoke -or ($quick -and !$changes)) {
        Invoke-CloudStep 'Skills' $python @('scripts/development/install_skills.py')
        Invoke-CloudStep 'Ruff' $python @('-m','ruff','check','apps/portal/backend','scripts/development','infrastructure/aws')
        Invoke-CloudTests 'architecture' @('scripts/development/test_harness.py')
    }
    if ($infra) {
        $bash = if ($IsWindows) {Join-Path $env:ProgramFiles 'Git/bin/bash.exe'} else {'bash'}
        foreach ($script in (git ls-files -- 'scripts/operations/*.sh' 'infrastructure/aws/*.sh')) {
            Invoke-CloudStep $script $bash @('-n',$script)
        }
        Invoke-CloudStep 'AWS Python syntax' $python @('-W','error','-m','compileall','-q','infrastructure/aws','-x','[\\/]private[\\/]')
        Invoke-CloudStep 'Template JSON' $python @('-c','import json; json.load(open("infrastructure/aws/cloudbox-qa-scaling.json", encoding="utf8"))')
        Invoke-CloudTests 'infra' @('infrastructure/aws/ha/test_settings.py','infrastructure/aws/test_lab_capacity.py')
    }
    if ($backend -or $smoke -or $needsPg) {
        Push-Location apps/portal/backend
        try {
            if ($backend) {Invoke-CloudTests 'backend' @('-m','not postgres')}
            if ($smoke) {
                $cases = @('tests/test_origin_guard.py','tests/test_frontend.py')
                if ($code -match 'storage') {$cases += 'tests/test_upload_retry.py'}
                if ($code -match 'authentication') {$cases += 'tests/test_otp.py'}
                Invoke-CloudTests 'smoke' (@('-m','not postgres')+$cases)
            }
            if ($needsPg) {
                $env:TEST_POSTGRES_URL=$previous.TEST_POSTGRES_URL
                $env:CLOUDBOX_DISPOSABLE_PG='1'
                try {Invoke-CloudTests 'postgres' @('-m','postgres')}
                finally {$env:TEST_POSTGRES_URL=$null; $env:CLOUDBOX_DISPOSABLE_PG=$null}
            }
        } finally {Pop-Location}
    }
    if ($Mode -in 'Local','Full','Frontend' -or $wide -or ($quick -and ($code -match '^(apps/portal/frontend|packages/)'))) {
        Test-CloudFrontend -Fast:$quick
    }
    if ($Mode -in 'Local','Full') {
        Invoke-CloudStep 'Payment rehearsal' $python @('-B','-I','scripts/development/check_payment_demo.py')
    }
    if ($LocalBrowser) {
        $params = @('scripts/development/check-browser.py','--local')
        if ($IsWindows) {$params += @('--channel','msedge')}
        Invoke-CloudStep 'Local browser' $python $params
    } elseif ($Mode -in 'Browser','Full') {
        if (!$UseBuiltImage) {Invoke-CloudStep 'Image' docker @('build','--platform','linux/amd64','-t','cloudbox-portal:ci','./apps/portal')}
        Invoke-CloudStep 'Browser' $python @('scripts/development/check-browser.py','--image','cloudbox-portal:ci')
    }
    if ($Mode -eq 'Full') {
        $bash = if ($IsWindows) {Join-Path $env:ProgramFiles 'Git/bin/bash.exe'} else {'bash'}
        Invoke-CloudStep 'HA rehearsal' $bash @('infrastructure/aws/rehearse-failover.sh')
    }
    Write-Host "CloudBox $Mode passed"
} finally {
    foreach ($key in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($key,$previous[$key],'Process')
    }
    Pop-Location
}

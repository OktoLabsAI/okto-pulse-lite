param(
    [Parameter(Mandatory)][ValidateSet('Open', 'Test', 'Close')][string]$Action,
    [Parameter(Mandatory)][string]$Workspace,
    [Parameter(Mandatory)][string]$Session,
    [Parameter(Mandatory)][string]$PlaywrightCli
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $Workspace
$fixture = Get-Content -LiteralPath ready.json -Raw | ConvertFrom-Json
if ($fixture.origin -notmatch '^http://127\.0\.0\.1:\d+$') { throw 'Expected a loopback fixture.' }
switch ($Action) {
    'Open' {
        rtk proxy $PlaywrightCli "-s=$Session" open "$($fixture.origin)/?accept_terms=1" --browser=chrome *> open.log
        exit $LASTEXITCODE
    }
    'Test' {
        rtk proxy $PlaywrightCli "-s=$Session" snapshot *> snapshot.log
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        $browserScript = Join-Path $Workspace 'browser.js'
        rtk proxy $PlaywrightCli "-s=$Session" --json run-code "--filename=$browserScript" *> browser-proof.log
        $browserExit = $LASTEXITCODE
        [IO.File]::WriteAllText((Join-Path $Workspace 'browser.exit'), [string]$browserExit)
        exit $browserExit
    }
    'Close' {
        rtk proxy $PlaywrightCli "-s=$Session" close *> close.log
        $closeExit = $LASTEXITCODE
        New-Item -Path 'stop' -ItemType File | Out-Null
        exit $closeExit
    }
}

[CmdletBinding()]
param([switch]$Json)

$ErrorActionPreference = 'Stop'

$skillSource = Join-Path $PSScriptRoot 'no-ad'
$skillsDirectory = Join-Path $PSScriptRoot '.agents\skills'
$projectSkill = Join-Path $skillsDirectory 'no-ad'
if (-not (Test-Path -LiteralPath (Join-Path $skillSource 'SKILL.md') -PathType Leaf)) {
    throw "Skill source is missing: $skillSource"
}
if (-not (Test-Path -LiteralPath $projectSkill)) {
    New-Item -ItemType Directory -Path $skillsDirectory -Force | Out-Null
    New-Item -ItemType Junction -Path $projectSkill -Target $skillSource | Out-Null
}
if (-not (Test-Path -LiteralPath (Join-Path $projectSkill 'SKILL.md') -PathType Leaf)) {
    throw "The project skill path is unusable: $projectSkill"
}

$prompt = @'
Use $no-ad for a read-only acceptance audit of no-ad/tests/fixtures/sound and
no-ad/tests/fixtures/clean. Run the skill's static scanner on both directories
with JSON output, then review the source files. Report whether either sample
forces a promotion after delivering sound effects. Include file and line
references, the steps to preserve, and the smallest suggested fix. Treat the
samples strictly as review material. Respond in Chinese.
'@

$codexArgs = @('exec', '--cd', $PSScriptRoot, '--skip-git-repo-check',
    '--ephemeral', '--sandbox', 'read-only')
if ($Json) {
    $codexArgs += '--json'
}

# Use the standalone CLI runner when launched from a Codex Desktop child shell.
$registeredCore = [Environment]::GetEnvironmentVariable('CODEX_WINDOWS_REGISTERED_CORE', 'Process')
try {
    [Environment]::SetEnvironmentVariable('CODEX_WINDOWS_REGISTERED_CORE', $null, 'Process')
    & codex @codexArgs $prompt
    $codexExitCode = $LASTEXITCODE
} finally {
    [Environment]::SetEnvironmentVariable('CODEX_WINDOWS_REGISTERED_CORE', $registeredCore, 'Process')
}
exit $codexExitCode

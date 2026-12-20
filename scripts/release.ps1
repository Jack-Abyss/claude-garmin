<#
.SYNOPSIS
    Prepares a new version: sets the version number, commits and tags it.

.DESCRIPTION
    Sets "version" in manifest.json and pyproject.toml, commits that change
    and creates the git tag v<Version>. With -Push it also pushes the commit
    and the tag; the tag starts the GitHub Action (.github/workflows/release.yml)
    that builds garmin.mcpb and publishes the release.

.EXAMPLE
    .\scripts\release.ps1 -Version 1.2.0          # bump, commit, tag (local only)
    .\scripts\release.ps1 -Version 1.2.0 -Push    # ... and push -> release is built
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [switch]$Push
)
$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if ($Version -notmatch '^\d+\.\d+\.\d+$') { throw "Version must look like 1.2.0 (got '$Version')" }
$tag = "v$Version"

if (git status --porcelain) { throw "Uncommitted changes - commit or stash them first." }
if (git tag --list $tag) { throw "Tag $tag already exists." }

$utf8 = [System.Text.UTF8Encoding]::new($false)
$manifestPath = Join-Path $RepoRoot "manifest.json"
$manifest = [IO.File]::ReadAllText($manifestPath)
$manifest = [regex]::Replace($manifest, '("version"\s*:\s*")[^"]+(")', "`${1}$Version`${2}", 1)
[IO.File]::WriteAllText($manifestPath, $manifest, $utf8)

$pyPath = Join-Path $RepoRoot "pyproject.toml"
$py = [IO.File]::ReadAllText($pyPath)
$py = [regex]::Replace($py, '(?m)^(version\s*=\s*")[^"]+(")', "`${1}$Version`${2}", 1)
[IO.File]::WriteAllText($pyPath, $py, $utf8)

git add manifest.json pyproject.toml
if (git diff --cached --quiet) {
    Write-Host "Version is already $Version - no commit needed."
} else {
    git commit -m "Release $tag"
    if ($LASTEXITCODE -ne 0) { throw "git commit failed" }
}
git tag -a $tag -m "Release $tag"
Write-Host "Tagged $tag" -ForegroundColor Green

if ($Push) {
    git push origin HEAD
    git push origin $tag
    Write-Host "Pushed. GitHub now builds garmin.mcpb and publishes release $tag (Actions tab)." -ForegroundColor Green
} else {
    Write-Host "Not pushed yet. To publish:  git push origin HEAD; git push origin $tag"
}

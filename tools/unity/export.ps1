param(
    [Parameter(Mandatory=$true)][string]$Editor,
    [Parameter(Mandatory=$true)][string]$Output,
    [string]$ProjectPath
)
$ErrorActionPreference = 'Stop'
$projectRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$editorPath = (Resolve-Path -LiteralPath $Editor).Path
$exportPath = [IO.Path]::GetFullPath($Output)
if (Test-Path -LiteralPath $exportPath) { throw 'Output must be a new folder.' }
$logFolder = Join-Path $projectRoot 'local_data/unity_logs'
New-Item -ItemType Directory -Force -Path $logFolder | Out-Null
$logPath = Join-Path $logFolder ('export-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.log')
$previousExport = $env:OBJECT3D_UNITY_EXPORT
try {
    $env:OBJECT3D_UNITY_EXPORT = $exportPath
    $unityProjectPath = if ($ProjectPath) { (Resolve-Path -LiteralPath $ProjectPath).Path } else { Join-Path $projectRoot 'unity/Viewer' }
    if (!(Test-Path -LiteralPath (Join-Path $unityProjectPath 'Assets/Editor/ViewerBuild.cs'))) { throw 'Viewer export script missing from project.' }
    $arguments = @('-batchmode', '-nographics', '-quit', '-job-worker-count', '2', '-background-job-worker-count', '2', '-buildTarget', 'Android', '-projectPath', "`"$unityProjectPath`"", '-executeMethod', 'Object3D.Viewer.Editor.ViewerBuild.ExportAndroid', '-logFile', "`"$logPath`"")
    $unityProcess = Start-Process -FilePath $editorPath -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
    if ($unityProcess.ExitCode -ne 0) { throw "Unity export failed. See $logPath" }
    if (!(Test-Path -LiteralPath (Join-Path $exportPath 'unityLibrary/build.gradle'))) { throw 'Unity did not produce unityLibrary.' }
    Write-Output "Export ready for integration review: $exportPath"
    Write-Output "Log: $logPath"
} finally {
    $env:OBJECT3D_UNITY_EXPORT = $previousExport
}

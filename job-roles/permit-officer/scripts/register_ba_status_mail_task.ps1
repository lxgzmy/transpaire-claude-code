<#
.SYNOPSIS
  Sets up (or replaces) the scheduled task that emails whether the Monday BA report draft went out.

.DESCRIPTION
  Run it once, in your own PowerShell 7 window on the server, from the Z: checkout, signed in as the
  account the task should run as (the same one as the draft task). It asks for that account's
  password: Windows keeps it with the task, so the check runs and the email goes whether or not
  anyone is signed in and whether or not the Claude app is open. Nothing else is changed. -Remove
  takes the task away.

  The task starts ba_weekly_status_mail.ps1 at 07:00 each Monday, Tuesday and Wednesday, half an hour
  after the draft task's first run of the day (a run missed while the server was off starts when it
  is back). Monday's email goes either way; Tuesday's and Wednesday's only when something needs a
  person.

  Before registering, put the address in runtime\permit-officer\state\ba-status-mail.json and prove
  it with: pwsh job-roles\permit-officer\scripts\ba_weekly_status_mail.ps1 -Test

.PARAMETER Show
  Say what would be registered, change nothing.
#>
param(
    [string]$TaskName = 'Transpire - BA report status email',
    [switch]$Show,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'

if ($Remove) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    "Removed: $TaskName"
    return
}

$drive = Get-PSDrive -Name Z -PSProvider FileSystem -ErrorAction SilentlyContinue
$share = if ($drive) { $drive.DisplayRoot } else { $null }
if (-not $share) { throw 'Z: is not a mapped network drive in this window. Map it, then run this again.' }
$share = $share.TrimEnd('\')
$wrapper = Join-Path $PSScriptRoot 'ba_weekly_status_mail.ps1'
if ($wrapper -notlike 'Z:\*') { throw "Run this from the Z: checkout; it was started from $wrapper." }
$wrapperOnShare = $share + $wrapper.Substring(2)

$pwsh = (Get-Command pwsh -ErrorAction Stop).Source
$argLine = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$wrapperOnShare`" -ShareRoot `"$share`""
$action = New-ScheduledTaskAction -Execute $pwsh -Argument $argLine
$days = 'Monday', 'Tuesday', 'Wednesday'
$time = '07:00'
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $days -At $time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$user = "$env:USERDOMAIN\$env:USERNAME"

"Task:     $TaskName"
"Runs as:  $user (whether or not anyone is signed in)"
"When:     $time each $($days -join ', ')"
"Starts:   $pwsh $argLine"
if ($Show) { 'Nothing registered (-Show).'; return }

$cred = Get-Credential -UserName $user -Message "Password for $user, kept by Windows with the scheduled task"
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Force `
    -Description 'Permit Officer: emails whether the Monday BA report draft went out (job-roles/permit-officer/scripts/ba_weekly_status_mail.ps1).' |
    Out-Null
Get-ScheduledTask -TaskName $TaskName | Get-ScheduledTaskInfo |
    Format-List TaskName, NextRunTime, LastRunTime, LastTaskResult

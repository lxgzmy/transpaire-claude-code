<#
.SYNOPSIS
  Runs the Monday BA draft status check and emails the result, started by the scheduled task that
  register_ba_status_mail_task.ps1 sets up (workflows/ba-weekly-report.md).

.DESCRIPTION
  Task Scheduler starts this with no mapped drives and nobody signed in, so it maps Z: to the share it
  is given, for this run only, runs ba_weekly_status.ps1, adds one line to
  runtime\permit-officer\logs\ba-weekly-status.log and sends one email: the subject says OK or what
  needs a person, the body is the status check as printed.

  On a Monday the email goes either way, so a Monday with no email means this check did not run. On
  any other day it goes only when something needs a person (the draft task tries again on Tuesday and
  Wednesday); -Always sends regardless.

  Who it goes to is in runtime\permit-officer\state\ba-status-mail.json, which is git-ignored (no
  address or server name is kept in the repo):

    { "to": ["someone@example.com"], "from": "someone@example.com" }

  Optional keys: "smtpHost" (default: the mail server the first recipient's domain publishes, which
  for Microsoft 365 takes mail for the company's own addresses without a sign-in), "port" (default
  25), "useTls" (default true), "credentialFile" (a file made with -SaveCredential, for a mail server
  that wants a sign-in).

  It changes nothing else: no draft is run, no task is touched. Exit codes: 0 sent (or nothing to
  send), 4 Z: could not be mapped, 6 the email could not be sent (the log line says why), 7 the
  settings file is missing or incomplete.

.PARAMETER ShareRoot
  The share Z: maps to, as the task was registered with (never written into the repo). Not needed in
  a window that already has Z:.

.PARAMETER Test
  Send a short test email and stop: proves the settings before the task is registered.

.PARAMETER NoSend
  Do everything but send: print the email instead, and write no log line.

.PARAMETER Always
  Send on any day, whatever the result.

.PARAMETER SaveCredential
  Ask for the mail server's sign-in and keep it, encrypted for this account on this server, beside
  the settings file. Only for a mail server that wants one.

.PARAMETER Config
  Another settings file (for testing).

.PARAMETER Logs
  Another logs folder (for testing).

.PARAMETER StatusScript
  Another status check (for testing).
#>
param(
    [string]$ShareRoot = '',
    [switch]$Test,
    [switch]$NoSend,
    [switch]$Always,
    [switch]$SaveCredential,
    [string]$Config = '',
    [string]$Logs = '',
    [string]$StatusScript = ''
)
$ErrorActionPreference = 'Stop'
$ShareRoot = $ShareRoot.TrimEnd('\')

if (-not (Test-Path -LiteralPath 'Z:\')) {
    if (-not $ShareRoot) { exit 4 }
    net use Z: $ShareRoot /persistent:no | Out-Null
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath 'Z:\')) { exit 4 }
}

# This script's folder on Z:, however the task named it (the Z: path or the share's own path).
$here = $PSScriptRoot
if ($ShareRoot -and $here.StartsWith($ShareRoot, [StringComparison]::OrdinalIgnoreCase)) {
    $here = 'Z:' + $here.Substring($ShareRoot.Length)
}
$repo = [IO.Path]::GetFullPath((Join-Path $here '..\..\..'))
if (-not $Logs) { $Logs = Join-Path $repo 'runtime\permit-officer\logs' }
if (-not $Config) { $Config = Join-Path $repo 'runtime\permit-officer\state\ba-status-mail.json' }
if (-not $StatusScript) { $StatusScript = Join-Path $here 'ba_weekly_status.ps1' }
$statusLog = Join-Path $Logs 'ba-weekly-status.log'
$credDefault = Join-Path (Split-Path -Parent $Config) 'ba-status-mail.cred.xml'

function Write-StatusLog([string]$line) {
    if ($NoSend) { return }
    $line = ($line -replace '\s+', ' ').Trim()
    try {
        New-Item -ItemType Directory -Force -Path $Logs | Out-Null
        Add-Content -LiteralPath $statusLog -Encoding utf8 -Value ('{0:yyyy-MM-dd HH:mm} | {1}' -f (Get-Date), $line)
    } catch { }
}

if ($SaveCredential) {
    $c = Get-Credential -Message 'Sign-in for the mail server (kept encrypted for this account on this server)'
    $c | Export-Clixml -LiteralPath $credDefault
    "Saved: $credDefault. Add `"credentialFile`": `"$(Split-Path -Leaf $credDefault)`" to $(Split-Path -Leaf $Config)."
    return
}

# ---- the settings
$cfg = $null
$cfgProblem = ''
try {
    $cfg = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
    if (-not @($cfg.to | Where-Object { $_ }).Count) { $cfgProblem = 'it names nobody under "to"' }
} catch {
    $cfgProblem = ($_.Exception.Message -split '\r?\n')[0].Trim()
}
if ($cfgProblem) {
    $say = "the settings file $Config is missing or incomplete ($cfgProblem)"
    Write-StatusLog "NEEDS A PERSON | the status email could not be sent: $say"
    "Not sent: $say."
    exit 7
}
$to = @($cfg.to | Where-Object { $_ })
$from = if ($cfg.from) { "$($cfg.from)" } else { $to[0] }

function Send-StatusMail([string]$subject, [string]$body) {
    $mailHost = "$($cfg.smtpHost)"
    if (-not $mailHost) {
        $domain = ($to[0] -split '@')[-1]
        $mx = Resolve-DnsName -Type MX -Name $domain | Where-Object { $_.NameExchange } |
            Sort-Object Preference | Select-Object -First 1
        if (-not $mx) { throw "no mail server is published for $domain" }
        $mailHost = $mx.NameExchange
    }
    $port = if ($cfg.port) { [int]$cfg.port } else { 25 }
    $msg = [Net.Mail.MailMessage]::new()
    $client = [Net.Mail.SmtpClient]::new($mailHost, $port)
    try {
        $msg.From = $from
        $to | ForEach-Object { $msg.To.Add($_) }
        $msg.Subject = $subject
        $msg.Body = $body
        $msg.SubjectEncoding = $msg.BodyEncoding = [Text.Encoding]::UTF8
        $client.EnableSsl = if ($null -ne $cfg.useTls) { [bool]$cfg.useTls } else { $true }
        $client.Timeout = 60000
        if ($cfg.credentialFile) {
            $credPath = "$($cfg.credentialFile)"
            if (-not [IO.Path]::IsPathRooted($credPath)) { $credPath = Join-Path (Split-Path -Parent $Config) $credPath }
            $client.Credentials = (Import-Clixml -LiteralPath $credPath).GetNetworkCredential()
        }
        $client.Send($msg)
    } finally {
        $msg.Dispose()
        $client.Dispose()
    }
}

function Get-Reason($err) {
    $e = $err.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    ($e.Message -split '\r?\n')[0].Trim()
}

if ($Test) {
    $subject = 'BA draft status email: test'
    $body = "This is a test from the server, sent $('{0:ddd dd/MM/yyyy HH:mm}' -f (Get-Date)).`r`n" +
        'If you can read it, the Monday BA draft status email can reach you. Check it did not land in Junk.'
    if ($NoSend) { "To: $($to -join ', ')"; "From: $from"; "Subject: $subject"; ''; $body; return }
    try { Send-StatusMail $subject $body } catch { "Not sent: $(Get-Reason $_)"; exit 6 }
    "Sent to $($to -join ', '). Check the inbox, and Junk."
    return
}

# ---- the check
$out = @()
$code = 1
try {
    if (-not (Test-Path -LiteralPath $StatusScript)) { throw "$StatusScript is not there" }
    $pwsh = (Get-Process -Id $PID).Path
    $out = @(& $pwsh -NoProfile -NonInteractive -File $StatusScript 2>&1 | ForEach-Object { "$_" })
    $code = $LASTEXITCODE
} catch {
    $out = @("The status check could not run: $(Get-Reason $_)")
}
$reasons = @($out | Where-Object { $_ -like '  - *' } | ForEach-Object { $_.Substring(4).Trim() })
$week = "$($out | Where-Object { $_ -like '  This week*' } | Select-Object -First 1)".Trim()
if ($code -eq 0 -and $out -contains 'BA report weekly draft: OK') {
    $state = 'OK'
    $subject = 'BA draft OK' + $(if ($week -match '^This week \(Monday ([\d.]+)\): (.+)$') { ", Monday $($Matches[1]): $($Matches[2])" } else { '' })
    $logText = "OK | $week"
} else {
    $state = 'NEEDS A PERSON'
    if (-not $reasons.Count) {
        $reasons = @("The status check did not finish (exit $code): $("$($out | Select-Object -Last 1)".Trim())")
    }
    $subject = "BA draft needs you: $($reasons[0])"
    $logText = "NEEDS A PERSON | $($reasons -join '; ')"
}
$subject = ($subject -replace '\s+', ' ').Trim()
if ($subject.Length -gt 200) { $subject = $subject.Substring(0, 197) + '...' }
$body = (@($out) + @('', "Checked $('{0:ddd dd/MM/yyyy HH:mm}' -f (Get-Date)) on the server by the scheduled status check.",
        'What to do for each reason: job-roles\permit-officer\workflows\ba-weekly-report.md, "No draft on a Monday?".')) -join "`r`n"

$due = $Always -or $state -ne 'OK' -or (Get-Date).DayOfWeek -eq 'Monday'
if ($NoSend) {
    "To: $($to -join ', ')"; "From: $from"; "Subject: $subject"
    "Would send: $(if ($due) { 'yes' } else { 'no (OK, and not a Monday)' })"; ''; $body
    return
}
if (-not $due) {
    Write-StatusLog "$logText | no email (OK, and not a Monday)"
    exit 0
}
try {
    Send-StatusMail $subject $body
    Write-StatusLog "$logText | emailed"
    exit 0
} catch {
    Write-StatusLog "$logText | EMAIL NOT SENT: $(Get-Reason $_)"
    exit 6
}

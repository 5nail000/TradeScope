"""Local plaintext credential for one explicitly enrolled Tickmill demo H."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from tickmill_capture import write_json


def _binding(root, login, server):
    exe = root/"terminal64.exe"
    if exe.resolve(strict=True) != exe or root.name != "H" or server != "Tickmill-Demo":
        raise SystemExit("Unexpected investor target")
    with exe.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").digest()
    target = f"TradeScope/investor/v1/{server}/{login}/{os.path.normcase(root)}"
    return hashlib.sha256(target.encode()+digest).hexdigest()


def _path(folder, *, create=False):
    if os.name != "nt" or sys.version_info < (3, 13):
        raise SystemExit("Saved investor access requires Windows and Python 3.13+")
    directory = folder/"credentials"
    path = directory/"investor.json"
    if path.resolve() != path.absolute():
        raise SystemExit("Refusing redirected investor storage")
    if create:
        directory.mkdir(mode=0o700, exist_ok=True)
    if not directory.is_dir():
        raise SystemExit("Missing private credential directory")
    # Reject pre-existing broad ACLs. No passwords pass through PowerShell.
    check = """
$ErrorActionPreference = 'Stop'
$me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$sid = [Security.Principal.SecurityIdentifier]
$owner = [IO.Directory]::GetAccessControl('.').GetOwner($sid).Value
$workspace = [IO.Directory]::GetAccessControl('..').GetOwner($sid).Value
if ($me -ne $owner -and $me -ne $workspace) { exit 1 }
$allowed = @($owner,'S-1-3-4','S-1-5-18','S-1-5-32-544')
foreach ($item in @('.', 'investor.json')) {
    if (!(Test-Path -LiteralPath $item)) { continue }
    $acl = if ($item -eq '.') { [IO.Directory]::GetAccessControl($item) }
           else { [IO.File]::GetAccessControl($item) }
    if ($acl.GetOwner($sid).Value -ne $owner) { exit 1 }
    if ($item -eq '.' -and !$acl.AreAccessRulesProtected) { exit 1 }
    $rules = $acl.GetAccessRules($true,$true,[Security.Principal.SecurityIdentifier])
    if (!$rules.Count) { exit 1 }
    foreach ($rule in $rules) {
        if ($rule.IdentityReference.Value -in $allowed) { continue }
        # The desktop owner can be granted read access to a worker-created file.
        $read = [int][Security.AccessControl.FileSystemRights]'ReadAndExecute, Synchronize'
        if ($rule.IdentityReference.Value -ne $workspace -or
            ([int]$rule.FileSystemRights -band (-bnot $read))) { exit 1 }
    }
}
"""
    shell = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    if subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command", check],
                      cwd=directory, capture_output=True, timeout=15).returncode:
        raise SystemExit("Refusing unverified investor storage permissions")
    return path


def save_investor(folder, root, login, server, password):
    if not isinstance(password, str) or not password or "\0" in password:
        raise SystemExit("Missing investor credential")
    path = _path(folder, create=True)
    record = {"target": _binding(root, login, server), "password": password}
    write_json(path, record)


def load_investor(folder, root, login, server):
    path = _path(folder)
    try:
        record = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise SystemExit("Missing or invalid local investor file") from None
    if not isinstance(record, dict) or record.get("target") != _binding(root, login, server):
        raise SystemExit("Investor file belongs to another terminal or account")
    value = record.get("password")
    if not isinstance(value, str) or not value or "\0" in value:
        raise SystemExit("Missing investor credential")
    return value

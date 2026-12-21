"""Synthetic Windows bench only. No MT5 executable, account, profile or connection."""
import os
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
PWSH = shutil.which("pwsh")
CHART = """<chart>
id=100
symbol=EURUSD
<expert>
name=WarmReplay
path=Experts\\WarmReplay.ex5
expertmode=0
<inputs>
</inputs>
</expert>
<window>
<indicator>
name=Main
path=
</indicator>
</window>
</chart>
"""
CONFIG = "[Common]\nServer=MetaQuotes-Demo\n[Experts]\nEnabled=0\n"
GUARD = """
$guard=Enter-BenchGuard $root
try {
    Write-Output "guard $($guard.Profiles) $($guard.Charts) $($guard.Bindings) $($guard.Experts)"
} finally {
    foreach ($handle in $guard.Handles) { $handle.Dispose() }
}
"""


@unittest.skipUnless(os.name == "nt" and PWSH, "Windows file sharing and PowerShell 7 required")
class BenchTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.root = home / "TradeScopeLab_load_synthetic" / "B"
        self.charts = self.root / "MQL5/Profiles/Charts"
        self.experts = self.root / "MQL5/Experts"
        self.chart = self.charts / "TradeScopeWarmup/chart01.chr"
        self.cfg = self.root / "Config/common.ini"
        self.scripts = home / "experiments"
        for folder in (self.chart.parent, self.cfg.parent, self.experts, self.root / "MQL5/Files",
                       self.scripts / "mql5", home / "private"):
            folder.mkdir(parents=True)
        (self.root / "terminal64.exe").write_bytes(b"synthetic inert file")
        self.cfg.write_text(CONFIG, encoding="utf-16")
        self.chart.write_text(CHART, encoding="utf-16")
        for worker in ("WarmReplay", "TickProbe", "SplitSender", "SplitWarm", "CostWarm", "PrefetchWarm", "JournalWarm", "TailWarm", "EntryWarm", "RepairWarm"):
            if worker not in ("CostWarm", "PrefetchWarm", "JournalWarm", "TailWarm", "EntryWarm", "RepairWarm"):
                for ext in (".ex5", ".mq5"):
                    (self.experts / (worker+ext)).write_bytes(b"synthetic prior program")
            (self.scripts / "mql5" / (worker+".ex5")).write_bytes(b"synthetic current program")
        for role, worker in enumerate(("SplitSender", "TickProbe", "SplitSender", "SplitWarm"), 2):
            (self.chart.parent / f"chart{role:02d}.chr").write_text(
                CHART.replace("WarmReplay", worker), encoding="utf-16")
        (self.chart.parent / "order.wnd").write_text("chart01.chr", encoding="utf-16")
        for script in ("run-tick-probe.ps1", "run-recover-warm.ps1", "bench-evidence.ps1"):
            shutil.copyfile(SCRIPTS / script, self.scripts / script)
        # Intercept the only process boundary before executing either real launcher.
        code = (SCRIPTS / "bench-profile.ps1").read_text(encoding="utf-8")
        start = code.index("function Start-BenchTerminal(")
        end = code.index("function Close-BenchLaunch(")
        stub = """function Start-BenchTerminal($Launch) {
    Write-Output "prepared"
    throw 'Synthetic stop before MT5'
}
"""
        code = code[:start] + stub + code[end:]
        self.assertNotIn("Start-Process", code)
        (self.scripts / "bench-profile.ps1").write_text(code, encoding="utf-8")

    def command(self, body):
        path = self.scripts / "fixture.ps1"
        path.write_text("""param([string]$root)
$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot 'bench-profile.ps1')
""" + body, encoding="utf-8")
        return [PWSH, "-NoProfile", "-NonInteractive", "-File", str(path), str(self.root)]

    def invoke(self, body, expected=None):
        output = subprocess.run(self.command(body), capture_output=True, timeout=30)
        logs = (output.stdout+output.stderr).decode(errors="replace")
        if expected is None:
            self.assertEqual(output.returncode, 0, logs)
        else:
            self.assertNotEqual(output.returncode, 0, logs)
            self.assertIn(expected, logs)
        return logs

    def snapshot(self):
        return {p: p.read_bytes() for folder in (self.charts, self.experts)
                for p in folder.rglob("*") if p.is_file()}

    def test_second_process_cannot_start_prior_programs_or_rewrite_charts(self):
        before = self.snapshot()
        cmd = self.command(GUARD.replace("} finally", "[void][Console]::ReadLine()\n} finally"))
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(), b"guard 1 5 5 4")
                for path, data in before.items():
                    if path.suffix in (".ex5", ".mq5"):
                        with self.assertRaises(PermissionError):
                            path.read_bytes()
                    else:
                        self.assertEqual(path.read_bytes(), data)
                        with self.assertRaises(PermissionError), path.open("r+b"):
                            pass
            finally:
                proc.communicate(b"\n", timeout=15)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(before, self.snapshot())

    def test_close_retries_same_process_and_checks_path_again(self):
        stub = """
$proc=[pscustomobject]@{HasExited=$false;Path=(Join-Path $root 'terminal64.exe');Calls=0}
$proc | Add-Member ScriptMethod Refresh {}
$proc | Add-Member ScriptMethod CloseMainWindow { $this.Calls++; return $true }
$proc | Add-Member ScriptMethod WaitForExit {
    if ($wrong) { $this.Path='other' }
    if (!$stuck -and $this.Calls -eq 2) { $this.HasExited=$true }
    return $this.HasExited
}
$launch=@{Root=$root;Process=$proc;Guard=@{Handles=@()};Profile='invalid'}
try { Close-BenchLaunch $launch } finally { Write-Output "calls=$($proc.Calls)" }
"""
        self.assertIn("calls=2", self.invoke(stub, "Wrong profile"))
        self.assertIn("calls=1", self.invoke("$wrong=$true\n"+stub, "Check test window B"))
        self.assertIn("calls=3", self.invoke("$stuck=$true\n"+stub, "Check test window B"))

    def test_malformed_or_ambiguous_chart_blocks_launch(self):
        for body in (CHART.replace("name=WarmReplay", "name=Other"),
                     CHART.replace("Experts\\", "..\\"),
                     CHART.replace("</chart>", "<script>\n</script>\n</chart>"),
                     CHART.replace("</expert>", "</expert>\n<expert>\n</expert>")):
            with self.subTest(body=body):
                self.chart.write_text(body, encoding="utf-16")
                self.invoke(GUARD, "throw")
                self.assertEqual(self.chart.read_text(encoding="utf-16"), body)

    def test_duplicate_demo_configuration_and_algo_enabled(self):
        for config in (CONFIG+"Enabled=0\n", CONFIG.replace("Enabled=0", "Enabled=1"),
                       CONFIG.replace("MetaQuotes-Demo", "Other"), CONFIG+"[Experts]\nEnabled=0\n"):
            with self.subTest(config=config):
                self.cfg.write_text(config, encoding="utf-16")
                self.invoke(GUARD, "throw")

    def test_missing_program_and_shared_program_refuse_and_release_handles(self):
        self.invoke("""
$path=Join-Path $root 'MQL5/Experts/SplitSender.ex5'
$file=[IO.File]::OpenRead($path)
try {
    try { $guard=Enter-BenchGuard $root; throw 'Unexpected success' }
    catch [System.Management.Automation.MethodInvocationException] { }
} finally { $file.Dispose() }
foreach ($f in Get-ChildItem (Join-Path $root 'MQL5/Profiles/Charts/TradeScopeWarmup')) {
    $stream=[IO.File]::Open($f.FullName,'Open','Read','None')
    $stream.Dispose()
}
""" + GUARD)
        (self.experts / "SplitSender.ex5").unlink()
        self.invoke(GUARD, "Missing prior program")

    def test_incomplete_mixed_and_invalid_readiness(self):
        body = "Test-BenchReady $root 11"
        def ready(role, context="A"):
            message = f"{context*64}:ready_{role}:1"
            proof = sha256(message.encode()).hexdigest().upper()
            return f"{message}|{proof}\r\n".encode("ascii")
        for i in range(10):
            (self.root / f"ready_{i}.txt").write_bytes(ready(i))
        last = self.root / "ready_10.txt"
        self.assertIn("False", self.invoke(body))
        last.write_bytes(ready(10, "B"))
        self.invoke(body, "Inconsistent readiness")
        last.write_bytes(ready(10).replace(b"A"*64, b"B"*64))
        self.invoke(body, "Inconsistent readiness")
        last.write_bytes(ready(9))
        self.invoke(body, "Malformed readiness")
        last.write_bytes(ready(10))
        self.assertIn("True", self.invoke(body))
        last.rename(self.root / "ready_99.txt")
        self.invoke(body, "Missing readiness role")

    def test_unreviewed_template_never_reaches_start(self):
        templates = self.root / "MQL5/Profiles/Templates"
        templates.mkdir()
        (templates / "default.tpl").write_text(CHART, encoding="utf-16")
        self.invoke(GUARD, "Unreviewed templates")

    def test_limit_is_checked_before_adding_profile(self):
        for i in range(97):
            (self.charts / str(i)).mkdir()
        self.assertIn("guard 98", self.invoke(GUARD))
        (self.charts / "last").mkdir()
        self.invoke(GUARD, "Too many profiles")

    def test_role_collision_refused(self):
        self.chart.write_text(CHART.replace("symbol=EURUSD", "symbol=EURUSD\nRole=1"), encoding="utf-16")
        self.invoke("& (Join-Path $PSScriptRoot 'run-tick-probe.ps1') -LabRoot $root -Trial Survey",
                    "Wrong chart assignment")

    def test_both_runners_preserve_old_profiles_after_interrupted_start(self):
        for script, args, count in (("run-recover-warm", "-Split -Scenarios 3", 11),
                                    ("run-tick-probe", "-Trial Survey", 1)):
            with self.subTest(script=script):
                before = self.snapshot()
                self.invoke(f"& (Join-Path $PSScriptRoot '{script}.ps1') -LabRoot $root {args}",
                            "Synthetic stop before MT5")
                self.assertEqual(before, self.snapshot())
                archive = self.root / "TradeScopeChartArchive"
                profile, = archive.glob(("Warm" if count == 11 else "Tick") + "*")
                binary, = profile.glob("TS*.ex5")
                self.assertEqual(binary.read_bytes(), b"synthetic current program")
                charts = sorted(profile.glob("*.chr"))
                self.assertEqual(len(charts), count)
                for i, chart in enumerate(charts):
                    body = chart.read_text(encoding="utf-16")
                    self.assertIn("path=Experts\\"+binary.name+"\n", body)
                    self.assertIn(f"Role={i}\n", body)

    def test_cost_requires_one_scenario_and_preserves_existing_files(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Cost -Scenarios "
        before = self.snapshot()
        self.invoke(body+"0,1", "Cost requires a single scenario")
        self.invoke(body+"0", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())

    def test_cost_attachment_requires_same_program_and_watch(self):
        body = """
. (Join-Path $PSScriptRoot 'bench-evidence.ps1')
$launch=[pscustomobject]@{Profile='Warm20000101000000';Binary='TSfixture.ex5'}
Assert-BenchAttachment $launch $root
"""
        (self.root/"ready_0.txt").write_text("A"*64+":ready_0:1")
        def attach(role, program="TSfixture", watch="B"):
            message = f"{'A'*64}:attached_{role}:Warm20000101000000:{program}:{watch*64}"
            proof = sha256(message.encode()).hexdigest().upper()
            (self.root/f"attached_{role}.txt").write_text(message+"|"+proof)
        for role in range(11):
            attach(role)
        self.invoke(body)
        attach(10, program="TSother")
        self.invoke(body, "Unexpected attachment")
        attach(10, watch="C")
        self.invoke(body, "Inconsistent Market Watch")

    def test_prefetch_only_uses_one_protected_rotation(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Prefetch "
        before = self.snapshot()
        for args in ("-Scenarios 0", "-Scenarios 3,3", "-Cost -Scenarios 3"):
            self.invoke(body+args, "Prefetch requires a single scenario")
        self.invoke(body+"-Scenarios 3", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())
        archive, = (self.root/"TradeScopeChartArchive").glob("Warm*")
        self.assertEqual(len(list(archive.glob("*.chr"))), 11)

    def test_journal_requires_twelve_charts_and_one_scenario(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Journal "
        before = self.snapshot()
        for args in ("-Scenarios 1", "-Scenarios 0,0", "-Prefetch -Scenarios 0"):
            self.invoke(body+args, "Journal requires a single scenario")
        self.invoke(body+"-Scenarios 0", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())
        archive, = (self.root/"TradeScopeChartArchive").glob("Warm*")
        self.assertEqual(len(list(archive.glob("*.chr"))), 12)

    def test_tail_isolated_and_not_combined_with_journal(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Tail "
        before = self.snapshot()
        self.invoke(body+"-Scenarios 0 -Journal", "Select exactly one journal variant")
        self.invoke(body+"-Scenarios 0,0", "Journal requires a single scenario")
        self.invoke(body+"-Scenarios 0", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())
        archive, = (self.root/"TradeScopeChartArchive").glob("Warm*")
        self.assertEqual(len(list(archive.glob("*.chr"))), 12)

    def test_repair_only_accepts_one_protected_session(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Repair "
        before = self.snapshot()
        self.invoke(body+"-Scenarios 0 -Entry", "Select exactly one journal variant")
        self.invoke(body+"-Scenarios 1", "Journal requires a single scenario")
        self.invoke(body+"-Scenarios 0", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())
        archive, = (self.root/"TradeScopeChartArchive").glob("Warm*")
        self.assertEqual(len(list(archive.glob("*.chr"))), 12)

    def test_entry_only_accepts_one_protected_session(self):
        body = "& (Join-Path $PSScriptRoot 'run-recover-warm.ps1') -LabRoot $root -Entry "
        before = self.snapshot()
        self.invoke(body+"-Scenarios 0 -Tail", "Select exactly one journal variant")
        self.invoke(body+"-Scenarios 0,0", "Journal requires a single scenario")
        self.invoke(body+"-Scenarios 0", "Synthetic stop before MT5")
        self.assertEqual(before, self.snapshot())
        archive, = (self.root/"TradeScopeChartArchive").glob("Warm*")
        self.assertEqual(len(list(archive.glob("*.chr"))), 12)

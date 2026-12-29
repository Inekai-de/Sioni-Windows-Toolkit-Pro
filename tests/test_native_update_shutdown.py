"""Windows integration test for the shipping Inno script's PrepareToInstall event.

Run separately from builds. It uses temporary folders, a disposable setup with
PrivilegesRequired=lowest, and two independent copies of a windowed Python host.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path




@unittest.skipUnless(sys.platform == "win32", "requires Windows and Inno Setup 7")
class NativeUpdateShutdown(unittest.TestCase):
    def test_waits_for_target_processes_and_leaves_other_installations_open(self):
        compiler = Path(os.environ["ISCC"])
        with tempfile.TemporaryDirectory(prefix="Sioni Update Test ") as tmp:
            root = Path(tmp)
            target, other = root / "installed ü", root / "other copy"
            tool = "Sioni Windows Toolkit Pro"
            normal_python = Path(sys.base_prefix)
            interpreter = normal_python / "python.exe"
            for directory in (target, other):
                directory.mkdir()
                shutil.copy2(interpreter, directory / (tool + ".exe"))
            worker = root / "host.py"
            worker.write_text(
                "import ctypes, sys, time\n"
                "from pathlib import Path\n"
                "ctypes.windll.user32.MessageBoxW(None, 'Test', sys.argv[1], 1)\n"
                "time.sleep(1.5)\n"
                "Path(sys.argv[2]).touch()\n", encoding="utf-8")
            marker = root / "installed.txt"
            marker.write_text("updated")
            active = next(Path("installer").glob("*.iss")).read_text(encoding="utf-8")
            custom_messages = active.split("[CustomMessages]", 1)[1].split("[Code]", 1)[0]
            english = "\n".join(line[3:] for line in custom_messages.splitlines() if line.startswith("en."))
            # Compile the actual delivery code, including its DLL declarations and event names.
            script = root / "harness.iss"
            script.write_text(
                '#define MyAppName "Sioni Windows Toolkit Pro"\n'
                '#define MyAppExeName "Sioni Windows Toolkit Pro.exe"\n'
                '#define MyAppVersion "3.0"\n#define MyAppDisplayVersion "3.0 Beta 10"\n'
                '[Setup]\nAppId=Sioni-Temp-Update-Test\nAppName=Test\nAppVersion=1\n'
                'PrivilegesRequired=lowest\nUninstallable=no\nUsePreviousAppDir=no\n'
                f'DefaultDirName={target}\nOutputDir={root}\nOutputBaseFilename=probe\n'
                'CloseApplications=no\nDisableProgramGroupPage=yes\n'
                '[Files]\nSource: "installed.txt"; DestDir: "{app}"; Flags: ignoreversion; BeforeInstall: CheckExit\n'
                '[CustomMessages]\n'+english+'\n[Code]\n' + active.split('[Code]',1)[1] +
                "\nprocedure CheckExit;\nbegin\n" +
                "  if not (FileExists(ExpandConstant('{src}\\closed-0')) and " +
                "FileExists(ExpandConstant('{src}\\closed-1'))) then " +
                "RaiseException('Setup copied files before both hosts finished');\nend;\n",
                encoding="utf-8-sig")
            subprocess.run([str(compiler), "/Q", str(script)], check=True, timeout=90)
            env = dict(os.environ, PYTHONHOME=str(normal_python),
                       PATH=str(normal_python)+os.pathsep+os.environ.get("PATH", ""))
            hosts = []
            try:
                for index, directory in enumerate((target, target, other)):
                    title = f"{tool} Test {os.getpid()}-{index}"
                    host = subprocess.Popen([str(directory/(tool+".exe")), str(worker), title,
                                             str(root/f"closed-{index}")], env=env, cwd=directory)
                    hosts.append(host)
                    limit = time.monotonic()+10
                    while not ctypes.windll.user32.FindWindowW(None, title):
                        self.assertIsNone(host.poll())
                        self.assertLess(time.monotonic(), limit, title)
                        time.sleep(.05)
                subprocess.run([str(root/"probe.exe"), "/VERYSILENT", "/NORESTART",
                                "/SUPPRESSMSGBOXES", "/SWTUPDATE=1"], timeout=65, check=True)
                self.assertTrue((target/"installed.txt").exists())
                self.assertTrue(all(host.poll() == 0 for host in hosts[:2]))
                self.assertTrue(all((root/f"closed-{i}").exists() for i in (0, 1)))
                self.assertIsNone(hosts[2].poll())
            finally:
                for host in hosts:
                    if host.poll() is None:
                        host.terminate()
                    host.wait(timeout=10)

import os
import unittest

SCRIPTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
NAMES = ("run-status.ps1", "install-task.ps1", "set-beszel-password.ps1")


def read(name):
    with open(os.path.join(SCRIPTS, name), "rb") as f:
        return f.read()


class ScriptsTests(unittest.TestCase):
    def test_scripts_exist(self):
        for name in NAMES:
            with self.subTest(script=name):
                self.assertTrue(os.path.isfile(os.path.join(SCRIPTS, name)))

    def test_scripts_are_ascii_only(self):
        # PowerShell 5.1 lee .ps1 sin BOM como ANSI: cualquier tilde o ñ se corrompería.
        for name in NAMES:
            with self.subTest(script=name):
                read(name).decode("ascii")

    def test_run_status_has_retry_loop_and_log_rotation(self):
        text = read("run-status.ps1").decode("ascii")
        self.assertIn("while ($true)", text)
        self.assertIn("Start-Sleep", text)
        self.assertIn("2MB", text)

    def test_install_task_is_logon_limited_and_idempotent(self):
        text = read("install-task.ps1").decode("ascii")
        self.assertIn("-AtLogOn", text)
        self.assertIn("Limited", text)
        # -Force reemplaza la tarea sin borrarla antes: si el registro falla, la anterior se conserva.
        self.assertIn("-Force", text)
        self.assertNotIn("Unregister-ScheduledTask", text)
        # Por SSH, $env:USERDOMAIN vale WORKGROUP y la cuenta resultante no existe.
        self.assertIn("WindowsIdentity]::GetCurrent().Name", text)
        self.assertNotIn("USERDOMAIN", text)
        self.assertIn("conhost.exe", text)

    def test_password_script_reads_securely_and_writes_without_bom(self):
        text = read("set-beszel-password.ps1").decode("ascii")
        self.assertIn("-AsSecureString", text)
        self.assertIn("UTF8Encoding($false)", text)
        self.assertNotIn("Write-Host $plain", text)
        self.assertNotIn("Write-Output $plain", text)


if __name__ == "__main__":
    unittest.main()

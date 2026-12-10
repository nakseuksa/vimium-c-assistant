import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
INSTALL_PATH = REPO_ROOT / "tools" / "install.py"
SKILL_SRC = REPO_ROOT / "skills" / "vimium-c"


class TestInstall(unittest.TestCase):
    def test_symlink_install_and_uninstall(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "vimium-c"
            p = subprocess.run(
                [sys.executable, str(INSTALL_PATH), "--dest", str(dest)],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue(dest.is_symlink())
            self.assertEqual(dest.resolve(), SKILL_SRC.resolve())

            p_rm = subprocess.run(
                [sys.executable, str(INSTALL_PATH), "--dest", str(dest), "--uninstall"],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_rm.returncode, 0, p_rm.stderr)
            self.assertFalse(dest.exists())
            self.assertFalse(dest.is_symlink())

    def test_copy_install_and_refuse_overwrite_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "vimium-c"
            dest.mkdir()
            (dest / "marker.txt").write_text("keep", encoding="utf-8")

            p_refuse = subprocess.run(
                [sys.executable, str(INSTALL_PATH), "--dest", str(dest), "--copy"],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_refuse.returncode, 1)
            self.assertTrue((dest / "marker.txt").exists())

            p_force = subprocess.run(
                [sys.executable, str(INSTALL_PATH), "--dest", str(dest), "--copy", "--force"],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p_force.returncode, 0, p_force.stderr)
            self.assertFalse(dest.is_symlink())
            self.assertTrue((dest / "scripts" / "vimium_cli.py").exists())


if __name__ == "__main__":
    unittest.main()

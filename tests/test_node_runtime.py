"""Launcher runtime discovery; no network, scraping, or user-profile changes."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "automation/node_runtime.sh"


class NodeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="raven runtime ")
        self.addCleanup(self.temp.cleanup)
        self.project = Path(self.temp.name)
        self.runtime = self.project / ".runtime/node/bin"
        self.runtime.mkdir(parents=True)
        node = shutil.which("node") or str(ROOT / ".runtime/node/bin/node")
        npm = shutil.which("npm") or str(ROOT / ".runtime/node/bin/npm")
        if not Path(node).exists() or not Path(npm).exists():
            self.skipTest("A working Node.js/npm installation is required")
        (self.runtime / "node").symlink_to(Path(node).resolve())
        (self.runtime / "npm").symlink_to(Path(npm).resolve())
        self.env = {"HOME": str(self.project), "PATH": "/usr/bin:/bin"}

    def run_helper(self, shell="/bin/bash", **extra):
        return subprocess.run(
            [shell, "-c", 'source "$1"; raven_find_node "$2" || exit $?; command -v node',
             "test", str(HELPER), str(self.project)],
            env={**self.env, **extra}, text=True, capture_output=True,
        )

    def test_minimal_gui_path_and_spaces(self):
        result = self.run_helper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.runtime / "node"))

    def test_zsh_without_version_manager_directories(self):
        if not Path("/bin/zsh").exists():
            self.skipTest("zsh is not installed")
        result = self.run_helper("/bin/zsh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.runtime / "node"))

    def test_explicit_runtime(self):
        result = self.run_helper(RAVEN_NODE_BIN=str(self.runtime))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_invalid_explicit_runtime_does_not_silently_fallback(self):
        result = self.run_helper(RAVEN_NODE_BIN=str(self.project / "missing"))
        self.assertNotEqual(result.returncode, 0)

    def test_reject_incompatible_node_then_find_local_runtime(self):
        old = self.project / "old/bin"
        old.mkdir(parents=True)
        for name in ("node", "npm"):
            stub = old / name
            stub.write_text("#!/bin/sh\nexit 1\n")
            stub.chmod(0o755)
        result = self.run_helper(PATH=f"{old}:/usr/bin:/bin")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.runtime / "node"))


if __name__ == "__main__":
    unittest.main()

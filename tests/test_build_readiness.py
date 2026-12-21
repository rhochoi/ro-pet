"""배포 빌드 준비: 배포 스크립트 문법 검사."""
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ReleaseBuildReadinessTest(unittest.TestCase):
    def test_release_scripts_have_valid_shell_syntax(self):
        for rel in ("scripts/build-app.sh", "scripts/build-dmg.sh", "scripts/make-appcast.sh", "scripts/release-preflight.sh"):
            r = subprocess.run(["bash", "-n", str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{rel}: {r.stderr}")


if __name__ == "__main__":
    unittest.main()

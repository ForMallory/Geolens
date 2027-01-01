import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from install_v3 import reference_manifest_sha, sha


class ReferenceManifestLineEndings(unittest.TestCase):
    def test_windows_checkout_and_modified_content(self):
        lf = b'{"role":"reference_candidate"}\n{"id":"ref_001"}\n'
        expected = hashlib.sha256(lf).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "manifest.jsonl"
            p.write_bytes(lf)
            self.assertEqual(reference_manifest_sha(p), expected)
            p.write_bytes(lf.replace(b"\n", b"\r\n"))
            self.assertEqual(reference_manifest_sha(p), expected)
            self.assertNotEqual(sha(p), expected)
            p.write_bytes(lf.replace(b"ref_001", b"ref_002"))
            self.assertNotEqual(reference_manifest_sha(p), expected)


if __name__ == "__main__":
    unittest.main()

import hashlib,os,tempfile,unittest
from pathlib import Path
from w3cal.bundled import read_firmware,firmware_path
from w3cal.firmware import SOURCE_HASH

class BundledFirmwareTests(unittest.TestCase):
    def test_pinned_base_and_cwd_independence(self):
        previous=Path.cwd()
        with tempfile.TemporaryDirectory() as tmp:
            try:
                # An unrelated update file in cwd must never replace the base.
                Path(tmp,'FPUPDATE.DAT').write_bytes(b'wrong')
                os.chdir(tmp)
                self.assertEqual(hashlib.sha256(read_firmware()).hexdigest(),SOURCE_HASH)
                self.assertEqual(len(read_firmware()),23725128)
            finally:os.chdir(previous)
    def test_explicit_invalid_base_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp,'wrong.DAT');p.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'完整性'):read_firmware(p)
            with self.assertRaisesRegex(ValueError,'无法读取'):read_firmware(Path(tmp,'missing.DAT'))
    def test_default_and_explicit_same_bytes(self):
        self.assertEqual(read_firmware(),read_firmware(firmware_path()))

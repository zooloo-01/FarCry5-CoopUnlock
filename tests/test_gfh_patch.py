#!/usr/bin/env python3
"""
Automated Sandbox Test Suite for Gun for Hire (GFH) Co-op Slot Unlock Patch.
Tests independent GFH patch, combined Tri-Gate + Camera + GFH, toggling,
idempotency, and in-place restoration without touching live game files.
"""

import sys
import shutil
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent.parent / "src"
sys.path.insert(0, str(SRC_DIR))

import patch_engine as pe

PRISTINE_BACKUP_PATH = Path(r"S:\Games\Far Cry 5\bin\FC_m64.dll.bak")


class TestGfhPatchIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not PRISTINE_BACKUP_PATH.exists():
            raise unittest.SkipTest(f"Pristine backup not found at {PRISTINE_BACKUP_PATH}")
        if pe.get_file_sha256(PRISTINE_BACKUP_PATH) != pe.ORIGINAL_SHA256:
            raise unittest.SkipTest("Pristine backup hash mismatch")

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="fc5_gfh_")
        self.dll_path = Path(self.test_dir) / "FC_m64.dll"
        shutil.copyfile(PRISTINE_BACKUP_PATH, self.dll_path)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_gfh_original_bytes_match_pristine(self):
        with open(self.dll_path, "rb") as f:
            for site in pe.GFH_PATCH_SITES:
                f.seek(site["offset"])
                actual = f.read(len(site["original"]))
                self.assertEqual(actual, site["original"], f"Mismatch at {site['name']}")
                self.assertEqual(len(site["original"]), len(site["patched"]))

    def test_02_apply_gfh_only(self):
        ok = pe.apply_patch(self.dll_path, players=2, camera_fix=False, gfh_fix=True)
        self.assertTrue(ok)
        info = pe.inspect_binary(self.dll_path)
        self.assertEqual(info["status"], "ORIGINAL_GFH_FIX")
        self.assertEqual(info["capacity"], 2)
        self.assertFalse(info["camera_fix_applied"])
        self.assertTrue(info["gfh_fix_applied"])

    def test_03_apply_tri_gate_3p_cam_gfh(self):
        ok = pe.apply_patch(self.dll_path, players=3, camera_fix=True, gfh_fix=True)
        self.assertTrue(ok)
        info = pe.inspect_binary(self.dll_path)
        self.assertEqual(info["status"], "PATCHED_TRI_GATE_CAM_GFH")
        self.assertEqual(info["capacity"], 3)
        self.assertTrue(info["camera_fix_applied"])
        self.assertTrue(info["gfh_fix_applied"])

        # Idempotency check
        h1 = info["sha256"]
        ok2 = pe.apply_patch(self.dll_path, players=3, camera_fix=True, gfh_fix=True)
        self.assertTrue(ok2)
        self.assertEqual(pe.get_file_sha256(self.dll_path), h1)

        # Toggle GFH off -> must return exact KNOWN_TRI_CAM_HASHES[3]
        ok3 = pe.apply_patch(self.dll_path, gfh_fix=False)
        self.assertTrue(ok3)
        self.assertEqual(pe.get_file_sha256(self.dll_path), pe.KNOWN_TRI_CAM_HASHES[3])

    def test_04_in_place_restore_without_backup(self):
        ok = pe.apply_patch(self.dll_path, players=4, camera_fix=True, gfh_fix=True)
        self.assertTrue(ok)

        # Remove .bak to force in-place restoration
        bak = self.dll_path.with_name("FC_m64.dll.bak")
        self.assertTrue(bak.exists())
        bak.unlink()

        ok_restore = pe.restore_original(self.dll_path)
        self.assertTrue(ok_restore)
        self.assertEqual(pe.get_file_sha256(self.dll_path), pe.ORIGINAL_SHA256)


if __name__ == "__main__":
    unittest.main()

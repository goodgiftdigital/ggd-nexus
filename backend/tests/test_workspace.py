import tempfile
import unittest
from pathlib import Path

from app.workspace import WorkspaceService


class WorkspaceServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.service = WorkspaceService(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_lists_reads_searches_and_creates_files_inside_workspace(self):
        (self.root / "notes.txt").write_text("Nexus workspace notes", encoding="utf-8")
        self.assertEqual(self.service.list_files()["files"][0]["name"], "notes.txt")
        self.assertEqual(self.service.read_file("notes.txt")["content"], "Nexus workspace notes")
        self.assertEqual(self.service.search_files("workspace")["matches"][0]["path"], "notes.txt")
        created = self.service.create_file("drafts/hello.txt", "Hello from Nexus")
        self.assertTrue(created["created"])
        self.assertEqual((self.root / "drafts/hello.txt").read_text(encoding="utf-8"), "Hello from Nexus")


    def test_creates_folder_and_moves_files_without_overwriting(self):
        self.service.create_folder("archive")
        (self.root / "notes.txt").write_text("keep", encoding="utf-8")
        moved = self.service.move_file("notes.txt", "archive/notes.txt")
        self.assertTrue(moved["moved"])
        self.assertFalse((self.root / "notes.txt").exists())
        self.assertEqual((self.root / "archive/notes.txt").read_text(encoding="utf-8"), "keep")
        (self.root / "other.txt").write_text("existing", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.service.move_file("archive/notes.txt", "other.txt")
        self.assertTrue((self.root / "archive/notes.txt").exists())

    def test_edits_only_the_exact_file_version_that_was_read(self):
        target = self.root / "draft.txt"
        target.write_text("version one", encoding="utf-8")
        snapshot = self.service.read_file("draft.txt")
        result = self.service.write_file("draft.txt", "version two", snapshot["sha256"])
        self.assertTrue(result["updated"])
        self.assertEqual(target.read_text(encoding="utf-8"), "version two")
        with self.assertRaisesRegex(ValueError, "changed since it was read"):
            self.service.write_file("draft.txt", "stale edit", snapshot["sha256"])

    def test_rejects_absolute_and_parent_traversal_paths(self):
        outside = self.root.parent / "outside.txt"
        for path in (str(outside), "../outside.txt", "nested/../../outside.txt"):
            with self.subTest(path=path):
                with self.assertRaises(ValueError):
                    self.service.read_file(path)

    def test_rejects_symlink_escape(self):
        outside = self.root.parent / "outside-secret.txt"
        outside.write_text("secret", encoding="utf-8")
        link = self.root / "escape.txt"
        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation is unavailable on this runner")
        with self.assertRaises(ValueError):
            self.service.read_file("escape.txt")

    def test_never_overwrites_existing_file(self):
        target = self.root / "existing.txt"
        target.write_text("keep me", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.service.create_file("existing.txt", "replace me")
        self.assertEqual(target.read_text(encoding="utf-8"), "keep me")

    def test_rejects_binary_and_oversized_files(self):
        (self.root / "binary.bin").write_bytes(b"\x00\xff")
        (self.root / "large.txt").write_text("x" * (self.service.max_file_bytes + 1), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.service.read_file("binary.bin")
        with self.assertRaises(ValueError):
            self.service.read_file("large.txt")


if __name__ == "__main__":
    unittest.main()


import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

import main
import auth


class SecurityTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

        self.root = Path(self.temp.name)
        self.password = "TestPassword2026!"

        storage_patch = patch.object(
            main, "STORAGE_DIR", self.root / "storage"
        )
        database_patch = patch.object(
            auth, "DB_PATH", self.root / "users.db"
        )

        storage_patch.start()
        database_patch.start()

        self.addCleanup(storage_patch.stop)
        self.addCleanup(database_patch.stop)

        self.directory = main.get_user_directory("alice")
        self.file = self.directory / "test.txt"
        self.file.write_bytes(b"Secret test message")

    def test_encryption_decryption(self):
        original = self.file.read_bytes()

        main.encrypt_file(self.file, self.password)

        encrypted = self.directory / "test.txt.enc"
        self.assertTrue(encrypted.exists())
        self.assertNotEqual(encrypted.read_bytes(), original)

        self.file.unlink()

        main.decrypt_file(encrypted, self.password)
        self.assertEqual(self.file.read_bytes(), original)

    def test_wrong_encryption_password(self):
        main.encrypt_file(self.file, self.password)
        self.file.unlink()

        encrypted = self.directory / "test.txt.enc"

        with self.assertRaises(ValueError):
            main.decrypt_file(encrypted, "WrongPassword!")

        self.assertFalse(self.file.exists())

    def test_secure_delete(self):
        main.secure_delete(self.file)
        self.assertFalse(self.file.exists())

    def test_authentication_success(self):
        auth.register_user("alice", self.password)
        self.assertTrue(
            auth.authenticate_user("alice", self.password)
        )

    def test_authentication_failure(self):
        auth.register_user("alice", self.password)
        self.assertFalse(
            auth.authenticate_user("alice", "WrongPassword!")
        )

    def test_unknown_user(self):
        self.assertFalse(
            auth.authenticate_user("unknown", self.password)
        )

    def test_invalid_username(self):
        with self.assertRaises(ValueError):
            auth.register_user("../admin", self.password)

    def test_short_password(self):
        with self.assertRaises(ValueError):
            auth.register_user("alice", "123")

    def test_path_traversal(self):
        with self.assertRaises(ValueError):
            main.validate_file("../test.txt", "alice")

    def test_absolute_path(self):
        with self.assertRaises(ValueError):
            main.validate_file("/etc/passwd", "alice")

    def test_command_injection(self):
        with self.assertRaises(ValueError):
            main.validate_name("test;ls.txt")

    def test_empty_filename(self):
        with self.assertRaises(ValueError):
            main.validate_name("")

    def test_long_filename(self):
        with self.assertRaises(ValueError):
            main.validate_name("a" * 201)

    def test_user_isolation(self):
        with self.assertRaises(ValueError):
            main.validate_file("test.txt", "bob")

    def test_symbolic_link(self):
        link = self.directory / "link.txt"
        link.symlink_to(self.file)

        with self.assertRaises(ValueError):
            main.validate_file("link.txt", "alice")

    def test_memory_cleanup(self):
        buffer = bytearray(b"secret")
        main.wipe_buffer(buffer)
        self.assertEqual(buffer, bytearray(6))

    def test_no_overwrite(self):
        main.encrypt_file(self.file, self.password)

        with self.assertRaises(FileExistsError):
            main.encrypt_file(self.file, self.password)


if __name__ == "__main__":
    unittest.main()

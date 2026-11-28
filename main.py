
import argparse
import getpass
import os
import re
import stat
import logging
import uuid
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.exceptions import InvalidTag

from auth import register_user, authenticate_user


BASE_DIR = Path(__file__).resolve().parent
STORAGE_DIR = BASE_DIR / "storage"
MAX_FILE_SIZE = 50 * 1024 * 1024

SESSION_ID = uuid.uuid4().hex

logging.basicConfig(
    filename=BASE_DIR / "security.log",
    level=logging.INFO,
    format=(
        "%(asctime)s | %(levelname)s | "
        f"session={SESSION_ID} | source=local-cli | "
        "%(message)s"
    )
)

logger = logging.getLogger("SecureFileManager")
class OutcomeFilter(logging.Filter):
    def filter(self, record):
        if record.levelno >= logging.WARNING:
            outcome = "failure"
        else:
            outcome = "success"

        record.msg = record.getMessage() + f" | outcome={outcome}"
        record.args = ()

        return True


logger.addFilter(OutcomeFilter())

def wipe_buffer(buffer):
    if isinstance(buffer, bytearray):
        buffer[:] = b"\x00" * len(buffer)


def derive_key(password, salt):
    kdf = Scrypt(
        salt=salt,
        length=32,
        n=2**14,
        r=8,
        p=1
    )
    return bytearray(kdf.derive(password.encode("utf-8")))


def get_user_directory(username):
    if not re.fullmatch(r"[a-z0-9_]{3,30}", username):
        raise ValueError("Invalid username.")

    if STORAGE_DIR.is_symlink():
        raise ValueError("Invalid storage.")

    STORAGE_DIR.mkdir(mode=0o700, exist_ok=True)

    directory = STORAGE_DIR / username

    if directory.is_symlink():
        raise ValueError("Invalid directory.")

    directory.mkdir(mode=0o700, exist_ok=True)

    if not directory.resolve().is_relative_to(STORAGE_DIR.resolve()):
        raise ValueError("Access denied.")

    os.chmod(directory, 0o700)

    return directory


def validate_name(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid file name.")

    if not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,199}",
        filename
    ):
        raise ValueError("Invalid file name.")


def validate_file(filename, username):
    validate_name(filename)

    directory = get_user_directory(username)
    path = directory / filename

    if path.is_symlink() or not path.is_file():
        raise ValueError("Invalid file.")

    if not path.resolve().is_relative_to(directory.resolve()):
        raise ValueError("Access denied.")

    if path.stat().st_nlink != 1:
        raise ValueError("Hard links are not allowed.")

    if path.stat().st_size > MAX_FILE_SIZE + 48:
        raise ValueError("File is too large.")

    return path


def read_file(path, limit):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)

    with os.fdopen(fd, "rb") as file:
        info = os.fstat(file.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Invalid file.")

        if info.st_nlink != 1 or info.st_size > limit:
            raise ValueError("Invalid file.")

        data = bytearray(file.read(limit + 1))

        if len(data) > limit:
            wipe_buffer(data)
            raise ValueError("File is too large.")

        return data


def write_file(path, data):
    validate_name(path.name)

    fd = os.open(
        path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
        0o600
    )

    with os.fdopen(fd, "wb") as file:
        file.write(data)


def encrypt_file(file_path, password):
    salt = os.urandom(16)
    nonce = os.urandom(12)

    key = bytearray()
    plaintext = bytearray()

    try:
        key = derive_key(password, salt)
        plaintext = read_file(file_path, MAX_FILE_SIZE)

        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)

        output_path = Path(str(file_path) + ".enc")

        write_file(
            output_path,
            b"SFM1" + salt + nonce + ciphertext
        )

        print("File encrypted successfully.")

    finally:
        wipe_buffer(key)
        wipe_buffer(plaintext)


def decrypt_file(file_path, password):
    if not file_path.name.endswith(".enc"):
        raise ValueError("Invalid encrypted file.")

    encrypted_data = read_file(file_path, MAX_FILE_SIZE + 48)

    key = bytearray()
    plaintext = bytearray()

    try:
        if len(encrypted_data) < 48:
            raise ValueError("Invalid encrypted file.")

        if encrypted_data[:4] != b"SFM1":
            raise ValueError("Invalid file format.")

        salt = bytes(encrypted_data[4:20])
        nonce = bytes(encrypted_data[20:32])
        ciphertext = encrypted_data[32:]

        key = derive_key(password, salt)
        aesgcm = AESGCM(key)

        try:
            plaintext = bytearray(
                aesgcm.decrypt(nonce, ciphertext, None)
            )
        except InvalidTag:
            raise ValueError("Authentication failed.") from None

        output_path = Path(str(file_path)[:-4])

        write_file(output_path, plaintext)

        print("File decrypted successfully.")

    finally:
        wipe_buffer(key)
        wipe_buffer(plaintext)
        wipe_buffer(encrypted_data)


def secure_delete(file_path):
    fd = os.open(file_path, os.O_WRONLY | os.O_NOFOLLOW)

    with os.fdopen(fd, "wb") as file:
        info = os.fstat(file.fileno())

        if not stat.S_ISREG(info.st_mode):
            raise ValueError("Invalid file.")

        if info.st_nlink != 1:
            raise ValueError("Invalid file.")

        remaining = info.st_size

        while remaining > 0:
            chunk_size = min(remaining, 65536)
            file.write(os.urandom(chunk_size))
            remaining -= chunk_size

        file.flush()
        os.fsync(file.fileno())

    file_path.unlink()

    print("File deleted successfully.")


class SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        logger.warning("event=invalid_arguments")
        print("Error: Invalid arguments.")
        raise SystemExit(2)


def main():
    parser = SafeArgumentParser(
        description="Secure File Manager"
    )

    parser.add_argument(
        "command",
        choices=["register", "encrypt", "decrypt", "delete"]
    )

    parser.add_argument("file", nargs="?")

    args = parser.parse_args()

    password = None
    file_password = None

    try:
        if args.command == "register":
            if args.file is not None:
                raise ValueError("Invalid arguments.")

            username = input("Enter username: ")
            password = getpass.getpass("Enter account password: ")

            register_user(username, password)
            get_user_directory(username)

            logger.info("event=registration_success")
            print("User registered successfully.")
            return

        validate_name(args.file)

        username = input("Enter username: ")
        password = getpass.getpass("Enter account password: ")

        if not authenticate_user(username, password):
            logger.warning("event=authentication_failed")
            print("Error: Authentication failed.")
            raise SystemExit(1)

        logger.info("event=authentication_success")

        file_path = validate_file(args.file, username)

        if args.command == "delete":
            confirmation = input("Type DELETE to confirm: ")

            if confirmation != "DELETE":
                print("Operation cancelled.")
                return

            secure_delete(file_path)

        else:
            file_password = getpass.getpass(
                "Enter file encryption password: "
            )

            if not 1 <= len(file_password) <= 128:
                raise ValueError("Invalid password.")

            if args.command == "encrypt":
                if len(file_password) < 12:
                    raise ValueError("Password too short.")

                encrypt_file(file_path, file_password)

            elif args.command == "decrypt":
                decrypt_file(file_path, file_password)

        logger.info(
            "event=file_operation_success action=%s",
            args.command
        )

    except FileExistsError:
        logger.warning("event=output_exists")
        print("Error: Output file already exists.")
        raise SystemExit(1)

    except ValueError:
        logger.warning("event=validation_or_authentication_failed")
        print("Error: Invalid input or authentication failed.")
        raise SystemExit(1)

    except OSError:
        logger.error("event=file_operation_failed")
        print("Error: File operation failed.")
        raise SystemExit(1)

    except (KeyboardInterrupt, EOFError):
        logger.warning("event=operation_cancelled")
        print("\nOperation cancelled.")
        raise SystemExit(1)

    except Exception:
        logger.error("event=unexpected_failure")
        print("Error: Operation failed.")
        raise SystemExit(1)

    finally:
        password = None
        file_password = None


if __name__ == "__main__":
    main()

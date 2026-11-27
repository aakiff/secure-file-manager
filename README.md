# Secure File Manager

## Project Overview

Secure File Manager is a Python command-line application developed for the Secure Programming course. It provides file encryption, decryption, user authentication, access control, and secure file deletion.

## Security Features

- AES-256-GCM authenticated encryption.
- Scrypt-based key derivation.
- User authentication with salted password hashes.
- SQLite database with parameterized SQL queries.
- Individual storage directories for users.
- Input validation and path traversal protection.
- Command injection prevention.
- Symbolic and hard link restrictions.
- Best-effort secure file deletion.
- Best-effort sensitive memory cleanup.
- Structured security logging.
- Generic error messages.
- Protection against accidental file overwriting.

## Installation

Clone the repository:

```bash
git clone https://github.com/aakiff/secure-file-manager.git
cd secure-file-manager
```

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Usage

Register a new user:

```bash
python main.py register
```

Place a file inside the user's directory at `storage/username/`.

Encrypt a file:

```bash
python main.py encrypt example.txt
```

Decrypt a file:

```bash
python main.py decrypt example.txt.enc
```

Delete a file:

```bash
python main.py delete example.txt
```

All file operations require user authentication. Encryption and decryption additionally require a file encryption password. Existing output files are not overwritten.

## Automated Testing

Run the test suite:

```bash
python -m unittest test_main -v
```

Checkpoint 3 testing results:

- Total tests: 17
- Passed: 17
- Failed: 0

## Security Limitations

Python does not guarantee complete removal of sensitive information from memory. Secure deletion is implemented on a best-effort basis because SSDs and modern file systems may retain physical copies of overwritten data.

User isolation is enforced at the application level and does not replace operating system access controls. The implementation is intended for educational purposes and has not undergone an independent security audit.

## Project Status

Checkpoint 3 implementation and automated testing completed.
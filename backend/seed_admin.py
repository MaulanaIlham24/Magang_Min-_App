import getpass
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from werkzeug.security import generate_password_hash

from backend.db import get_connection


def main():
    print("=== Buat / Perbarui Akun Admin ===")
    nama = input("Nama admin [default: Admin Utama]: ").strip() or "Admin Utama"
    email = input("Email admin [default: admin@magang.local]: ").strip().lower() or "admin@magang.local"

    if "@" not in email:
        print("Error: format email tidak valid.")
        return

    password = getpass.getpass("Password admin (minimal 6 karakter, memang disembunyikan saat diketik): ")
    if len(password) < 6:
        print("Error: password minimal 6 karakter.")
        return

    password_hash = generate_password_hash(password)

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id_user FROM users WHERE email = %s", (email,))
            existing = cursor.fetchone()

            if existing:
                cursor.execute(
                    """
                    UPDATE users
                    SET nama = %s, password_hash = %s, role = 'admin'
                    WHERE id_user = %s
                    """,
                    (nama, password_hash, existing["id_user"]),
                )
                print(f"OK: Akun admin '{email}' berhasil diperbarui (id_user={existing['id_user']}).")
            else:
                cursor.execute(
                    """
                    INSERT INTO users (nama, email, password_hash, role)
                    VALUES (%s, %s, %s, 'admin')
                    """,
                    (nama, email, password_hash),
                )
                print(f"OK: Akun admin '{email}' berhasil dibuat (id_user={cursor.lastrowid}).")


if __name__ == "__main__":
    main()
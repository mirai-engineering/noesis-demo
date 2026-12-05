import csv
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).parent
SCRIPT = ROOT / "import_csv.py"


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        csv.writer(file).writerows(rows)


class ImportCsvTest(unittest.TestCase):
    def import_rows(self, rows):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        csv_path = root / "Connections.csv"
        db_path = root / "prospects.sqlite"
        write_csv(csv_path, rows)
        completed = subprocess.run(["python3", str(SCRIPT), str(db_path), str(csv_path)], capture_output=True, text=True)
        return completed, sqlite3.connect(db_path)

    def test_import_keeps_name_company_and_title_locally_and_drops_contact_columns(self):
        completed, db = self.import_rows([
            ["Notes:"], [],
            ["First Name", "Last Name", "URL", "Email Address", "Company", "Position", "Connected On"],
            ["Ada", "Example", "https://example.invalid/a", "ada@example.invalid", "Mayo Clinic", "Health AI Lead", "1 Jan 2000"],
            ["Bea", "Example", "https://example.invalid/b", "bea@example.invalid", "See https://secret.invalid", "Founder", "1 Jan 2000"],
            ["No", "Facts", "https://example.invalid/c", "no@example.invalid", "", "", "1 Jan 2000"],
        ])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        rows = db.execute("SELECT name, company, role FROM contacts ORDER BY id").fetchall()
        self.assertEqual(rows, [("Ada Example", "Mayo Clinic", "Health AI Lead"), ("Bea Example", "See", "Founder")])
        stored = " ".join(" ".join(row) for row in rows)
        self.assertNotIn("example.invalid", stored)
        self.assertNotIn("@", stored)
        self.assertEqual(db.execute("SELECT label FROM dataset").fetchone()[0], "Connections.csv")

    def test_failed_import_leaves_the_previous_dataset(self):
        completed, db = self.import_rows([
            ["First Name", "Last Name", "Company", "Position"],
            ["Ada", "Example", "Mayo Clinic", "Health AI Lead"],
        ])
        self.assertEqual(completed.returncode, 0, completed.stderr)
        db.close()
        bad = Path(tempfile.mkdtemp()) / "bad.csv"
        self.addCleanup(lambda: bad.unlink(missing_ok=True))
        write_csv(bad, [["Not", "a", "linkedin", "export"]])
        db_path = completed.args[2]
        failed = subprocess.run(["python3", str(SCRIPT), db_path, str(bad)], capture_output=True, text=True)
        self.assertEqual(failed.returncode, 1)
        again = sqlite3.connect(db_path)
        self.assertEqual(again.execute("SELECT name FROM contacts").fetchone()[0], "Ada Example")


if __name__ == "__main__":
    unittest.main()

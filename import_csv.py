"""Import a LinkedIn Connections.csv into the desktop app's SQLite database."""

import csv
import re
import sqlite3
import sys
from pathlib import Path

FIELDS = ("First Name", "Last Name", "Company", "Position")
SCHEMA = """
CREATE TABLE IF NOT EXISTS dataset (label TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    role TEXT NOT NULL,
    score INTEGER CHECK(score BETWEEN 0 AND 100),
    reason TEXT,
    thesis TEXT,
    model TEXT
);
"""


def scrub(value):
    cleaned = " ".join(re.sub(r"https?://\S+|www\.\S+|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", " ", value, flags=re.I).split())
    if not cleaned or not cleaned.isprintable():
        return ""
    return cleaned[:160].strip()


def read_connections(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = csv.reader(file, strict=True)
        for header in rows:
            if set(FIELDS) <= set(header):
                break
        else:
            raise ValueError("No LinkedIn Connections.csv header found.")
        indexes = [header.index(field) for field in FIELDS]
        connections = []
        for row in rows:
            if not row:
                continue
            if len(row) != len(header):
                raise ValueError("A LinkedIn export row does not match its header.")
            first, last, company, position = (row[index].strip() for index in indexes)
            company, position = scrub(company), scrub(position)
            if not company and not position:
                continue
            connections.append((" ".join(part for part in (first, last) if part), company, position))
    if not connections:
        raise ValueError("No eligible connections.")
    return connections


def import_csv(db_path, csv_path):
    connections = read_connections(Path(csv_path))
    with sqlite3.connect(db_path) as connection:
        connection.executescript(SCHEMA)
        connection.execute("BEGIN")
        connection.execute("DELETE FROM contacts")
        connection.execute("DELETE FROM dataset")
        connection.execute("INSERT INTO dataset (label) VALUES (?)", (Path(csv_path).name,))
        connection.executemany("INSERT INTO contacts (name, company, role) VALUES (?, ?, ?)", connections)
        connection.execute("COMMIT")


def main():
    if len(sys.argv) != 3:
        raise SystemExit(2)
    try:
        import_csv(sys.argv[1], sys.argv[2])
    except (OSError, UnicodeError, csv.Error, sqlite3.Error, ValueError):
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()

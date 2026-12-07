import sys
import json
import os

DB_FILE = "data.db"
records = []


# Custom list-based index
def set_value(key, value):
    for record in records:
        if record[0] == key:
            record[1] = value
            return
    records.append([key, value])


def get_value(key):
    for record in records:
        if record[0] == key:
            return record[1]
    return None


# Append new records to disk
def save_value(key, value):
    with open(DB_FILE, "a") as file:
        file.write(json.dumps([key, value]) + "\n")
        file.flush()
        os.fsync(file.fileno())


# Rebuild the index on startup
def load_database():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as file:
            for line in file:
                try:
                    key, value = json.loads(line)
                    set_value(key, value)
                except ValueError:
                    continue


def main():
    load_database()

    for line in sys.stdin:
        parts = line.strip().split()

        if not parts:
            continue

        command = parts[0].upper()

        if command == "SET" and len(parts) >= 3:
            key = parts[1]
            value = " ".join(parts[2:])
            save_value(key, value)
            set_value(key, value)
            print("OK", flush=True)

        elif command == "GET" and len(parts) == 2:
            value = get_value(parts[1])
            print(value if value is not None else "NULL",
                  flush=True)

        elif command == "EXIT":
            break

        else:
            print("ERROR", flush=True)


if __name__ == "__main__":
    main()

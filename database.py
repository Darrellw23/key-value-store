import sys

# Custom in-memory index using a list
records = []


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


def main():
    for line in sys.stdin:
        parts = line.strip().split()

        if not parts:
            continue

        command = parts[0].upper()

        if command == "SET" and len(parts) >= 3:
            set_value(parts[1], " ".join(parts[2:]))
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

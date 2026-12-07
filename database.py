import sys
import json
import os
import time
import copy

DB_FILE = "data.db"
records = []
transaction = None
pending = []


# Custom list-based index
def set_value(key, value, expiry=None):
    for record in records:
        if record[0] == key:
            record[1] = value
            record[2] = expiry
            return
    records.append([key, value, expiry])


def find_record(key):
    for record in records:
        if record[0] == key:
            if record[2] is not None:
                if time.time() >= record[2]:
                    records.remove(record)
                    return None
            return record
    return None


def get_value(key):
    record = find_record(key)
    return record[1] if record else None


def delete_value(key):
    record = find_record(key)
    if record:
        records.remove(record)
        return 1
    return 0


# Append changes to disk
def write_log(changes):
    with open(DB_FILE, "a") as file:
        file.write(json.dumps(changes) + "\n")
        file.flush()
        os.fsync(file.fileno())


def save_value(key, value, expiry=None):
    change = [key, value, expiry]

    if transaction is not None:
        pending.append(change)
    else:
        write_log([change])


# Rebuild database on startup
def load_database():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as file:
            for line in file:
                try:
                    data = json.loads(line)

                    if not isinstance(data[0], list):
                        data = [data]

                    for change in data:
                        key, value = change[:2]
                        expiry = (
                            change[2]
                            if len(change) > 2 else None
                        )

                        if key is None:
                            records.clear()
                        elif value is None:
                            delete_value(key)
                        else:
                            set_value(key, value, expiry)

                except (ValueError, IndexError):
                    continue


def main():
    global transaction, pending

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

        elif command == "DEL" and len(parts) == 2:
            key = parts[1]
            save_value(key, None)
            print(delete_value(key), flush=True)

        elif command == "EXISTS" and len(parts) == 2:
            print(int(find_record(parts[1]) is not None),
                  flush=True)

        elif command == "MSET" and len(parts) >= 3 \
                and len(parts) % 2 == 1:
            for i in range(1, len(parts), 2):
                key = parts[i]
                value = parts[i + 1]
                save_value(key, value)
                set_value(key, value)
            print("OK", flush=True)

        elif command == "MGET" and len(parts) >= 2:
            values = []
            for key in parts[1:]:
                value = get_value(key)
                values.append(
                    value if isinstance(value, str) else "NULL"
                )
            print(" ".join(values), flush=True)

        elif command == "EXPIRE" and len(parts) == 3:
            record = find_record(parts[1])

            try:
                seconds = int(parts[2])
            except ValueError:
                print("ERROR", flush=True)
                continue

            if record:
                expiry = time.time() + seconds
                save_value(record[0], record[1], expiry)
                record[2] = expiry
                print("1", flush=True)
            else:
                print("0", flush=True)

        elif command == "TTL" and len(parts) == 2:
            record = find_record(parts[1])

            if record is None:
                print("-2", flush=True)
            elif record[2] is None:
                print("-1", flush=True)
            else:
                remaining = max(
                    0, int(record[2] - time.time())
                )
                print(remaining, flush=True)

        elif command == "RANGE" and len(parts) == 3:
            keys = []
            for record in records[:]:
                key = record[0]
                if find_record(key) is not None:
                    if parts[1] <= key <= parts[2]:
                        keys.append(key)
            print(" ".join(sorted(keys)), flush=True)

        elif command == "HSET" and len(parts) >= 4:
            key = parts[1]
            field = parts[2]
            value = " ".join(parts[3:])
            record = find_record(key)

            if record is None:
                fields = []
                expiry = None
            elif isinstance(record[1], list) \
                    and record[1][0] == "hash":
                fields = copy.deepcopy(record[1][1])
                expiry = record[2]
            else:
                print("ERROR", flush=True)
                continue

            added = 1

            for item in fields:
                if item[0] == field:
                    item[1] = value
                    added = 0
                    break

            if added:
                fields.append([field, value])

            data = ["hash", fields]
            save_value(key, data, expiry)
            set_value(key, data, expiry)
            print(added, flush=True)

        elif command == "HGET" and len(parts) == 3:
            data = get_value(parts[1])
            result = "NULL"

            if isinstance(data, list) and data[0] == "hash":
                for field, value in data[1]:
                    if field == parts[2]:
                        result = value
                        break

            print(result, flush=True)

        elif command == "HGETALL" and len(parts) == 2:
            data = get_value(parts[1])
            result = []

            if isinstance(data, list) and data[0] == "hash":
                for field, value in data[1]:
                    result.extend([field, value])

            print(" ".join(result), flush=True)

        elif command in ("LPUSH", "RPUSH") and len(parts) >= 3:
            key = parts[1]
            value = " ".join(parts[2:])
            record = find_record(key)

            if record is None:
                items = []
                expiry = None
            elif isinstance(record[1], list) \
                    and record[1][0] == "list":
                items = copy.deepcopy(record[1][1])
                expiry = record[2]
            else:
                print("ERROR", flush=True)
                continue

            if command == "LPUSH":
                items.insert(0, value)
            else:
                items.append(value)

            data = ["list", items]
            save_value(key, data, expiry)
            set_value(key, data, expiry)
            print(len(items), flush=True)

        elif command == "LRANGE" and len(parts) == 4:
            data = get_value(parts[1])

            try:
                start = int(parts[2])
                stop = int(parts[3])
            except ValueError:
                print("ERROR", flush=True)
                continue

            if data is None:
                print("", flush=True)
                continue

            if not isinstance(data, list) or data[0] != "list":
                print("ERROR", flush=True)
                continue

            items = data[1]
            size = len(items)

            if start < 0:
                start += size

            if stop < 0:
                stop += size

            start = max(0, start)
            stop = min(size - 1, stop)

            if start > stop:
                print("", flush=True)
            else:
                print(" ".join(items[start:stop + 1]),
                      flush=True)

        elif command in ("INCR", "DECR") and len(parts) == 2:
            key = parts[1]
            record = find_record(key)

            if record is None:
                number = 0
                expiry = None
            else:
                expiry = record[2]

                try:
                    number = int(record[1])
                except (ValueError, TypeError):
                    print("ERROR", flush=True)
                    continue

            if command == "INCR":
                number += 1
            else:
                number -= 1

            save_value(key, str(number), expiry)
            set_value(key, str(number), expiry)
            print(number, flush=True)

        elif command == "FLUSHDB" and len(parts) == 1:
            save_value(None, None)
            records.clear()
            print("OK", flush=True)

        elif command == "BEGIN":
            if transaction is not None:
                print("ERROR", flush=True)
            else:
                transaction = copy.deepcopy(records)
                pending = []
                print("OK", flush=True)

        elif command == "COMMIT":
            if transaction is None:
                print("ERROR", flush=True)
            else:
                if pending:
                    write_log(pending)
                transaction = None
                pending = []
                print("OK", flush=True)

        elif command == "ABORT":
            if transaction is None:
                print("ERROR", flush=True)
            else:
                records[:] = transaction
                transaction = None
                pending = []
                print("OK", flush=True)

        elif command == "EXIT":
            break

        else:
            print("ERROR", flush=True)


if __name__ == "__main__":
    main()

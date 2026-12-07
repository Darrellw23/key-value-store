"""Persistent key-value database with transaction support."""

import copy
import json
import os
import sys
import time

DB_FILE = "data.db"
records = []
transaction = None
pending = []


def set_value(key, value, expiry=None):
    """Insert or update a record in the custom index."""
    for record in records:
        if record[0] == key:
            record[1] = value
            record[2] = expiry
            return
    records.append([key, value, expiry])


def find_record(key):
    """Find a record and remove it if expired."""
    for record in records:
        if record[0] == key:
            if record[2] is not None:
                if time.time() >= record[2]:
                    records.remove(record)
                    return None
            return record
    return None


def get_value(key):
    """Retrieve a stored value."""
    record = find_record(key)
    return record[1] if record else None


def delete_value(key):
    """Remove a record from the index."""
    record = find_record(key)
    if record:
        records.remove(record)
        return 1
    return 0


def write_log(changes):
    """Append changes to persistent storage."""
    with open(DB_FILE, "a") as file:
        file.write(json.dumps(changes) + "\n")
        file.flush()
        os.fsync(file.fileno())


def save_value(key, value, expiry=None):
    """Save immediately or stage a transaction change."""
    change = [key, value, expiry]

    if transaction is not None:
        pending.append(change)
    else:
        write_log([change])


def load_database():
    """Rebuild the index from the append-only log."""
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

                except (ValueError, IndexError, TypeError):
                    continue


def output(value):
    """Write a response to standard output."""
    print(value, flush=True)


def range_keys(start, end):
    """Return sorted keys within optional boundaries."""
    if start in ('""', "''"):
        start = ""

    if end in ('""', "''"):
        end = ""

    keys = []

    for record in records[:]:
        key = record[0]

        if find_record(key) is None:
            continue

        lower = not start or key >= start
        upper = not end or key <= end

        if lower and upper:
            keys.append(key)

    return sorted(keys)


def push_item(command, key, value):
    """Add an item to either end of a list."""
    record = find_record(key)

    if record is None:
        items = []
        expiry = None
    elif isinstance(record[1], list) \
            and record[1][0] == "list":
        items = copy.deepcopy(record[1][1])
        expiry = record[2]
    else:
        output("ERROR")
        return

    if command == "LPUSH":
        items.insert(0, value)
    else:
        items.append(value)

    data = ["list", items]
    save_value(key, data, expiry)
    set_value(key, data, expiry)
    output(len(items))


def pop_item(command, key):
    """Remove and return an item from either end."""
    record = find_record(key)

    if record is None:
        output("")
        return

    if not isinstance(record[1], list) \
            or record[1][0] != "list":
        output("ERROR")
        return

    items = copy.deepcopy(record[1][1])
    expiry = record[2]

    if not items:
        output("")
        return

    if command == "LPOP":
        value = items.pop(0)
    else:
        value = items.pop()

    if items:
        data = ["list", items]
        save_value(key, data, expiry)
        set_value(key, data, expiry)
    else:
        save_value(key, None)
        delete_value(key)

    output(value)


def list_range(key, start, stop):
    """Return list items within inclusive indexes."""
    data = get_value(key)

    try:
        start = int(start)
        stop = int(stop)
    except ValueError:
        output("ERROR")
        return

    if data is None:
        output("END")
        return

    if not isinstance(data, list) or data[0] != "list":
        output("ERROR")
        return

    items = data[1]
    size = len(items)

    if start < 0:
        start += size

    if stop < 0:
        stop += size

    start = max(0, start)
    stop = min(size - 1, stop)

    if start <= stop:
        for item in items[start:stop + 1]:
            output(item)

    output("END")


def main():
    """Read and execute database commands."""
    global transaction, pending

    load_database()

    for line in sys.stdin:
        parts = line.strip().split()

        if not parts:
            continue

        command = parts[0].upper()

        # Basic key-value commands
        if command == "SET" and len(parts) >= 3:
            key = parts[1]
            value = " ".join(parts[2:])
            save_value(key, value)
            set_value(key, value)
            output("OK")

        elif command == "GET" and len(parts) == 2:
            value = get_value(parts[1])
            output(value if value is not None else "")

        elif command == "DEL" and len(parts) == 2:
            key = parts[1]
            save_value(key, None)
            output(delete_value(key))

        elif command == "EXISTS" and len(parts) == 2:
            output(int(find_record(parts[1]) is not None))

        # Multiple-key operations
        elif command == "MSET" and len(parts) >= 3 \
                and len(parts) % 2 == 1:
            for i in range(1, len(parts), 2):
                key = parts[i]
                value = parts[i + 1]
                save_value(key, value)
                set_value(key, value)
            output("OK")

        elif command == "MGET" and len(parts) >= 2:
            for key in parts[1:]:
                value = get_value(key)
                output(value if isinstance(value, str) else "")

        # Expiration commands
        elif command == "EXPIRE" and len(parts) == 3:
            record = find_record(parts[1])

            try:
                seconds = int(parts[2])
            except ValueError:
                output("ERROR")
                continue

            if record:
                expiry = time.time() + seconds
                save_value(record[0], record[1], expiry)
                record[2] = expiry
                output(1)
            else:
                output(0)

        elif command == "TTL" and len(parts) == 2:
            record = find_record(parts[1])

            if record is None:
                output(-2)
            elif record[2] is None:
                output(-1)
            else:
                remaining = max(
                    0, int(record[2] - time.time())
                )
                output(remaining)

        # Sorted range queries
        elif command == "RANGE" and len(parts) == 3:
            for key in range_keys(parts[1], parts[2]):
                output(key)

            output("END")

        # Hash operations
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
                output("ERROR")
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
            output(added)

        elif command == "HGET" and len(parts) == 3:
            data = get_value(parts[1])
            result = "NULL"

            if isinstance(data, list) and data[0] == "hash":
                for field, value in data[1]:
                    if field == parts[2]:
                        result = value
                        break

            output(result)

        elif command == "HGETALL" and len(parts) == 2:
            data = get_value(parts[1])
            result = []

            if isinstance(data, list) and data[0] == "hash":
                for field, value in data[1]:
                    result.extend([field, value])

            output(" ".join(result))

        # List operations
        elif command in ("LPUSH", "RPUSH") and len(parts) >= 3:
            push_item(command, parts[1], " ".join(parts[2:]))

        elif command in ("LPOP", "RPOP") and len(parts) == 2:
            pop_item(command, parts[1])

        elif command == "LRANGE" and len(parts) == 4:
            list_range(parts[1], parts[2], parts[3])

        # Integer counters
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
                    output("ERROR")
                    continue

            if command == "INCR":
                number += 1
            else:
                number -= 1

            save_value(key, str(number), expiry)
            set_value(key, str(number), expiry)
            output(number)

        # Persistent database reset
        elif command == "FLUSHDB" and len(parts) == 1:
            save_value(None, None)
            records.clear()
            output("OK")

        # Transaction management
        elif command == "BEGIN":
            if transaction is not None:
                output("ERROR")
            else:
                transaction = copy.deepcopy(records)
                pending = []
                output("OK")

        elif command == "COMMIT":
            if transaction is None:
                output("ERROR")
            else:
                if pending:
                    write_log(pending)
                transaction = None
                pending = []
                output("OK")

        elif command == "ABORT":
            if transaction is None:
                output("ERROR")
            else:
                records[:] = transaction
                transaction = None
                pending = []
                output("OK")

        elif command == "EXIT":
            break

        else:
            output("ERROR")


if __name__ == "__main__":
    main()

"""Automated tests for the key-value database."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DATABASE = Path(__file__).resolve().with_name("database.py")


class DatabaseTests(unittest.TestCase):
    """Test database commands and persistent storage."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def run_commands(self, commands):
        """Execute commands in an isolated test database."""
        result = subprocess.run(
            [sys.executable, str(DATABASE)],
            input="\n".join(commands + ["EXIT"]) + "\n",
            text=True,
            capture_output=True,
            cwd=self.directory.name,
            timeout=10,
            check=True,
        )
        return result.stdout.splitlines()

    def test_set_get(self):
        result = self.run_commands([
            "SET name Darrell",
            "GET name",
        ])
        self.assertEqual(result, ["OK", "Darrell"])

    def test_persistence(self):
        self.run_commands(["SET major IT"])
        result = self.run_commands(["GET major"])
        self.assertEqual(result, ["IT"])

    def test_delete(self):
        result = self.run_commands([
            "SET color blue",
            "DEL color",
            "EXISTS color",
        ])
        self.assertEqual(result, ["OK", "1", "0"])

    def test_transaction_abort(self):
        result = self.run_commands([
            "SET balance 100",
            "BEGIN",
            "SET balance 200",
            "ABORT",
            "GET balance",
        ])
        self.assertEqual(
            result, ["OK", "OK", "OK", "OK", "100"]
        )

    def test_transaction_commit(self):
        self.run_commands([
            "BEGIN",
            "SET balance 300",
            "COMMIT",
        ])
        result = self.run_commands(["GET balance"])
        self.assertEqual(result, ["300"])

    def test_hash(self):
        result = self.run_commands([
            "HSET student major IT",
            "HGET student major",
        ])
        self.assertEqual(result, ["1", "IT"])

    def test_list(self):
        result = self.run_commands([
            "LPUSH fruits apple",
            "RPUSH fruits banana",
            "LRANGE fruits 0 -1",
            "LPOP fruits",
        ])
        self.assertEqual(
            result, ["1", "2", "apple", "banana", "END", "apple"]
        )

    def test_counter(self):
        result = self.run_commands([
            "SET counter 10",
            "INCR counter",
            "DECR counter",
        ])
        self.assertEqual(result, ["OK", "11", "10"])

    def test_flushdb(self):
        self.run_commands([
            "SET name Darrell",
            "FLUSHDB",
        ])
        result = self.run_commands(["EXISTS name"])
        self.assertEqual(result, ["0"])


if __name__ == "__main__":
    unittest.main()

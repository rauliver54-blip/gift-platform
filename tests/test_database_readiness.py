import unittest
from unittest.mock import MagicMock, patch

from app.database import check_database_connection


class DatabaseReadinessCheckTests(unittest.TestCase):
    def test_executes_lightweight_query(self):
        connection = MagicMock()
        context = MagicMock()
        context.__enter__.return_value = connection

        with patch("app.database._connect", return_value=context) as connect:
            check_database_connection()

        connect.assert_called_once_with()
        connection.execute.assert_called_once_with("SELECT 1")
        connection.execute.return_value.fetchone.assert_called_once_with()

    def test_propagates_connection_failure(self):
        with patch("app.database._connect", side_effect=RuntimeError("connection failed")):
            with self.assertRaisesRegex(RuntimeError, "connection failed"):
                check_database_connection()


if __name__ == "__main__":
    unittest.main()

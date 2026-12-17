import unittest

import app as app_module


class RecordingConnection:
    def __init__(self, identity):
        self.identity = identity
        self.statements = []
        self.commits = 0

    def execute(self, query):
        self.statements.append(query)
        if "COUNT(*) AS c" in query:
            return RecordingResult({"c": 0})
        if "IDENT_CURRENT" in query:
            return RecordingResult({"current_ident": self.identity})
        return RecordingResult({})

    def commit(self):
        self.commits += 1


class RecordingResult:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class CustomerIdentityTests(unittest.TestCase):
    def test_new_customer_table_keeps_sql_server_first_identity_at_one(self):
        conn = RecordingConnection(identity=1)

        app_module.reseed_identity_if_empty(conn, "customers", seed=0)

        self.assertFalse(any("DBCC CHECKIDENT" in query for query in conn.statements))
        self.assertEqual(conn.commits, 0)

    def test_used_empty_customer_table_reseeds_to_small_namespace(self):
        conn = RecordingConnection(identity=25)

        app_module.reseed_identity_if_empty(conn, "customers", seed=0)

        self.assertTrue(any("DBCC CHECKIDENT ('customers', RESEED, 0)" in query for query in conn.statements))
        self.assertEqual(conn.commits, 1)


if __name__ == "__main__":
    unittest.main()

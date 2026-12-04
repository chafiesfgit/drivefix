"""Run: python -m unittest tools/proof/test_multi_server_proof.py"""
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("proof", pathlib.Path(__file__).with_name("multi_server_proof.py"))
proof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)


class SummarizeTests(unittest.TestCase):
    def test_counts_distinct_machines_and_health(self):
        inst = {n: [{"address": f"10.0.0.{i + 1}", "port": 4001 + i, "passing": True}] for i, n in enumerate(proof.SERVICES)}
        inst["s3-mechanic"].append({"address": "10.0.0.3", "port": 4003, "passing": False})  # 2nd copy, same machine, sick
        rows, machines = proof.summarize(inst, {n: 200 for n in proof.SERVICES})
        self.assertEqual(len(machines), 6)
        s3 = next(r for r in rows if r["service"] == "s3-mechanic")
        self.assertEqual((s3["healthy"], len(s3["instances"])), (1, 2))

    def test_missing_service_is_reported(self):
        rows, machines = proof.summarize({}, {})
        self.assertEqual(machines, set())
        self.assertIn("NOT REGISTERED", proof.render(rows, machines, "c", "g"))


if __name__ == "__main__":
    unittest.main()

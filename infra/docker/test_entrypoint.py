"""Run:  python -m unittest infra/docker/test_entrypoint.py   (standard library only)"""
import importlib.util
import os
import pathlib
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("entrypoint", pathlib.Path(__file__).with_name("entrypoint.py"))
entrypoint = importlib.util.module_from_spec(spec)
spec.loader.exec_module(entrypoint)


class ServiceDefinitionTests(unittest.TestCase):
    def setUp(self):
        self.d = entrypoint.service_definition("s2-parts", 4002, "10.0.0.5", "/s2")

    def test_identity(self):
        self.assertEqual((self.d["Name"], self.d["Port"], self.d["Address"]), ("s2-parts", 4002, "10.0.0.5"))
        self.assertEqual(self.d["ID"], "s2-parts-10.0.0.5-4002")  # one id per instance: several instances can register

    def test_health_check_uses_the_health_route(self):
        self.assertEqual(self.d["Check"]["HTTP"], "http://10.0.0.5:4002/health")
        self.assertIn("DeregisterCriticalServiceAfter", self.d["Check"])

    def test_traefik_tags_route_the_prefix_and_strip_it(self):
        tags = self.d["Tags"]
        self.assertIn("traefik.enable=true", tags)
        self.assertIn("traefik.http.routers.s2-parts.rule=PathPrefix(`/s2`)", tags)
        self.assertIn("traefik.http.middlewares.s2-parts-strip.stripprefix.prefixes=/s2", tags)
        self.assertIn("traefik.http.routers.s2-parts.middlewares=s2-parts-strip", tags)


class MetricsDirTests(unittest.TestCase):
    def test_folder_is_created_emptied_and_exported(self):
        with tempfile.TemporaryDirectory() as root:
            folder = os.path.join(root, "prom")
            os.makedirs(folder)
            open(os.path.join(folder, "counter_1.db"), "w").close()
            try:
                entrypoint.prepare_metrics_dir(folder)
                self.assertEqual(os.listdir(folder), [])
                self.assertEqual(os.environ["PROMETHEUS_MULTIPROC_DIR"], folder)
            finally:
                os.environ.pop("PROMETHEUS_MULTIPROC_DIR", None)


if __name__ == "__main__":
    unittest.main()

from django.test import Client, SimpleTestCase


class MetricsTests(SimpleTestCase):
    def test_metrics_counts_requests_by_route_and_hides_health(self):
        client = Client()
        client.get("/health")
        client.get("/definitely-not-a-route")
        text = client.get("/metrics").content.decode()
        self.assertIn("drivefix_http_requests_total", text)
        self.assertIn("drivefix_http_request_duration_seconds_bucket", text)
        self.assertIn('route="unmatched"', text)
        self.assertNotIn('route="/health"', text)  # the Consul probe is not traffic

    def test_metrics_is_not_served_through_the_gateway(self):
        response = Client().get("/metrics", HTTP_X_FORWARDED_FOR="203.0.113.7")
        self.assertEqual(response.status_code, 404)

import unittest

from etl.infra.supabase_client import create_service_client


class CreateServiceClientTests(unittest.TestCase):
    def test_postgrest_uses_http1_not_http2(self):
        # Dummy JWT-shaped key — create_client only checks non-empty URL/key.
        client = create_service_client(
            "https://example.supabase.co",
            "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.e30.x",
        )
        self.assertFalse(client.postgrest.session._transport._pool._http2)


if __name__ == "__main__":
    unittest.main()
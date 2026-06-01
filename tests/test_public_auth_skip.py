"""Public read-only API routes must bypass the global JWT gate."""
import server


def test_public_routes_in_auth_skip():
    for path in (
        "/api/platform/status",
        "/api/public/whitelabel",
        "/api/billing/plans",
    ):
        assert path in server._AUTH_SKIP, f"{path} must be in _AUTH_SKIP"

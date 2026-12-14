"""Start a disposable OAuth-enabled workshop stack and obtain its two service tokens."""
import json
import os
import secrets
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen


def service_token(issuer, client_id, secret):
    form = urlencode({"grant_type": "client_credentials", "client_id": client_id,
                      "client_secret": secret}).encode()
    try:
        with urlopen(issuer + "/protocol/openid-connect/token", form, timeout=20) as response:
            return json.load(response)["access_token"]
    except HTTPError as error:
        error.close()
        raise RuntimeError(f"Keycloak token request for {client_id} returned HTTP {error.code}.") from None


@contextmanager
def access_stack(compose):
    root = Path(__file__).resolve().parents[1]
    project = "gravitino-access-" + secrets.token_hex(6)
    command = [*compose, "-p", project, "-f", str(root / "compose.access.yaml")]
    env = dict(os.environ, WORKSHOP_ADMIN_SECRET=secrets.token_urlsafe(32),
               WORKSHOP_AGENT_SECRET=secrets.token_urlsafe(32))

    def run_compose(*args, timeout=20):
        result = subprocess.run([*command, *args], cwd=root, env=env, capture_output=True,
                                timeout=timeout)
        if result.returncode:
            lines = result.stderr.decode(errors="replace").strip().splitlines()
            detail = lines[-1] if lines else f"exit code {result.returncode}"
            raise RuntimeError(f"Docker Compose {args[0]} failed for {project}: {detail}")
        return result.stdout

    def endpoint(service, port):
        address = run_compose("port", service, port).decode().strip()
        return "http://" + address

    print("Starting PostgreSQL, Keycloak and Gravitino. The first run downloads the images.", flush=True)
    try:
        run_compose("up", "-d", "--wait", timeout=None)
        catalog = endpoint("skg-catalog", "8090")
        issuer = endpoint("keycloak", "8080") + "/realms/workshop"
        admin = service_token(issuer, "workshop-admin", env["WORKSHOP_ADMIN_SECRET"])
        agent = service_token(issuer, "sales-agent", env["WORKSHOP_AGENT_SECRET"])
        yield catalog, admin, agent, run_compose
    finally:
        already_failing = sys.exc_info()[0] is not None
        try:
            run_compose("down", "--volumes", "--timeout", "3", timeout=90)
        except (OSError, RuntimeError, subprocess.SubprocessError) as error:
            if not already_failing:
                raise
            print(f"Could not clean up {project}: {error}", file=sys.stderr)

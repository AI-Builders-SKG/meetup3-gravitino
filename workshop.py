#!/usr/bin/env python3
"""Register a relational catalog, inspect it, and record or replay an agent decision."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from http import HTTPStatus
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = os.getenv("GRAVITINO_URL", "http://localhost:8090").rstrip("/")
LAKE = BASE + "/api/metalakes/meetup"
SCHEMA = LAKE + "/catalogs/commerce/schemas/sales"
TABLES = ("transactions", "accounts")
CATALOG_EXEC = ("exec", "-T", "skg-catalog")
AUDIT_LOG = "logs/gravitino_audit.log"
DEFAULT_MODELS = {"ollama": "qwen3:1.7b", "openrouter": "openai/gpt-4.1-mini"}
QUESTION = ("For a product sale, is joining transactions.customer_id to accounts.account_id "
            "supported by the catalog evidence?")
SYSTEM = ("First call inspect_sale_identifiers with an empty JSON object {} as arguments. Give a short decision "
          "about the proposed equality. Cite both column comments. Identify missing evidence. "
          "Never invent a mapping or run SQL.")
TOOL = {"type": "function", "function": {
    "name": "inspect_sale_identifiers",
    "description": "Load both candidate sales table definitions and column comments from Gravitino.",
    "parameters": {"type": "object", "properties": {}, "required": []},
}}


def request(url, body=None, accept="application/vnd.gravitino.v1+json", *, bearer=None, method=None):
    data = None if body is None else json.dumps(body).encode()
    req = Request(url, data, {"Accept": accept, "Content-Type": "application/json"}, method=method)
    if bearer:
        req.add_unredirected_header("Authorization", f"Bearer {bearer}")
    with urlopen(req, timeout=300) as response:
        return json.load(response)


def register(base=BASE, *, bearer=None):
    catalog = {"name": "commerce", "type": "RELATIONAL", "provider": "jdbc-postgresql",
               "properties": {"jdbc-url": "jdbc:postgresql://skg-source:5432/postgres",
                              "jdbc-driver": "org.postgresql.Driver", "jdbc-database": "postgres",
                              "jdbc-user": "postgres", "jdbc-password": "workshop"}}
    for url, payload in [(base + "/api/metalakes", {"name": "meetup"}),
                         (base + "/api/metalakes/meetup/catalogs", catalog)]:
        try:
            request(url, payload, bearer=bearer)
        except HTTPError as error:
            if error.code != 409:
                raise


def inspect_tables(schema_url=SCHEMA, *, bearer=None):
    evidence = []
    for name in TABLES:
        url = f"{schema_url}/tables/{name}"
        table = request(url, bearer=bearer)["table"]
        evidence.append({"url": url, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                         "table": table["name"], "columns": table["columns"]})
    return evidence


def chat(provider, model, messages, options, *, request_tool):
    if provider == "openrouter":
        token = os.getenv("OPENROUTER_API_KEY")
        if not token:
            token_file = Path(__file__).resolve().with_name(".openrouter-token")
            if token_file.is_file():
                token = token_file.read_text(encoding="utf-8").strip()
        if not token:
            raise ValueError("Put the OpenRouter key in .openrouter-token in the workshop folder or set OPENROUTER_API_KEY.")
        body = {"model": model, "messages": messages, "tools": [TOOL], **options,
                "tool_choice": "required" if request_tool else "none"}
        result = request("https://openrouter.ai/api/v1/chat/completions", body,
                         "application/json", bearer=token)
        if not result.get("choices"):
            raise ValueError("OpenRouter returned no completion. Check the model and account limits.")
        return result["model"], result["choices"][0]["message"]

    url = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/") + "/api/chat"
    body = {"model": model, "stream": False, "think": False, "options": options, "messages": messages}
    if request_tool:
        body["tools"] = [TOOL]
    result = request(url, body, "application/json")
    return result["model"], result["message"]


def record(trace_path, provider, model=None, lookup=inspect_tables):
    if trace_path.exists():
        raise FileExistsError(f"{trace_path} already exists. Use a fresh trace filename.")
    model = model or DEFAULT_MODELS[provider]
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": QUESTION}]
    options = {"temperature": 0}
    model_used, call = chat(provider, model, messages, options, request_tool=True)
    calls = call.get("tool_calls") or []
    if len(calls) != 1 or calls[0]["function"]["name"] != TOOL["function"]["name"]:
        raise ValueError("Model did not request the provided metadata tool. Use a tool-capable model.")
    # This fixed lookup always reads both tables. Model-supplied fields never select a URL.
    messages.append(call)
    if provider == "openrouter":
        if not calls[0].get("id"):
            raise ValueError("OpenRouter returned a tool call without an ID.")
        tool_reply = {"role": "tool", "tool_call_id": calls[0]["id"]}
    else:
        tool_reply = {"role": "tool", "tool_name": TOOL["function"]["name"]}
    tool_reply["content"] = json.dumps(lookup())
    messages.append(tool_reply)
    _, last = chat(provider, model, messages, options, request_tool=False)
    if not (last.get("content") or "").strip():
        raise ValueError("Model returned an empty decision")
    messages.append(last)
    trace = {"recorded_at": datetime.now(timezone.utc).isoformat(), "provider": provider, "model": model_used,
             "options": options, "tools": [TOOL], "messages": messages}
    with trace_path.open("x") as output:
        json.dump(trace, output, indent=2)
    print(last["content"])


def compose_command():
    return ["docker-compose"] if shutil.which("docker-compose") else ["docker", "compose"]


def follow_logs(*, include_server):
    root = Path(__file__).resolve().parent
    files = [AUDIT_LOG]
    if include_server:
        files.append("logs/gravitino-server.log")
    list_catalogs = [
        "docker", "ps", "--filter", "label=com.docker.compose.service=skg-catalog",
        "--filter", f"label=com.docker.compose.project.working_dir={root}",
        "--format", '{{.ID}}\t{{.Label "com.docker.compose.project"}}',
    ]
    # A new catalog may still be creating its audit file. Closing stdin stops
    # the parent shell, so both the startup wait and tail follow its lifetime.
    follow_files = """
        project=$1
        lines=$2
        shift 2
        (
            until [ -r "$1" ]; do
                kill -0 "$$" 2>/dev/null || exit 0
                sleep 0.2
            done
            exec tail --pid=$$ -s 0.2 -n "$lines" -v -F "$@"
        ) 2>&1 | sed -u "s/^/[$project] /" &
        cat >/dev/null
    """
    followers = {}
    print("Watching for workshop Gravitino containers. Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            for container, process in list(followers.items()):
                if process.poll() is not None:
                    process.stdin.close()
                    del followers[container]
            catalogs = subprocess.check_output(list_catalogs, text=True, timeout=10)
            for row in catalogs.splitlines():
                container, project = row.split("\t")
                if container not in followers:
                    print(f"Following Gravitino logs for {project}.", flush=True)
                    lines = "+1" if project.startswith("gravitino-access-") else "5"
                    followers[container] = subprocess.Popen(
                        ["docker", "exec", "-i", container, "sh", "-c", follow_files, "sh",
                         project, lines, *files], stdin=subprocess.PIPE)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for process in followers.values():
            process.stdin.close()
        for process in followers.values():
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def show_table_audit(run_compose, offset, *, principal=None):
    expected = {f"meetup.commerce.sales.{table}" for table in TABLES}
    deadline = time.monotonic() + 4
    while expected and time.monotonic() < deadline:
        chunk = run_compose(*CATALOG_EXEC, "tail", "-c", f"+{offset + 1}", AUDIT_LOG)
        for row in chunk.splitlines(keepends=True):
            if not row.endswith(b"\n"):
                break
            offset += len(row)
            line = row.decode().rstrip("\r\n")
            fields = line.split("\t")
            if len(fields) < 5 or fields[2] != "LOAD_TABLE" or fields[3] not in expected:
                continue
            if principal is not None and fields[1] != principal:
                continue
            print(line, flush=True)
            if fields[4] == "SUCCESS":
                expected.remove(fields[3])
        if expected:
            time.sleep(0.2)
    if expected:
        print("Audit records have not appeared yet for " + ", ".join(sorted(expected)), file=sys.stderr)
    return not expected


def demo():
    root = Path(__file__).resolve().parent
    compose = compose_command()

    def run_compose(*command):
        return subprocess.check_output([*compose, *command], cwd=root, timeout=15)

    endpoint = run_compose("port", "skg-catalog", "8090").decode().strip()
    if not endpoint:
        raise ValueError("Start the local workshop Compose stack before running the demo.")
    schema_url = f"http://{endpoint}/api/metalakes/meetup/catalogs/commerce/schemas/sales"
    # Confirm auditing is available before sending a model request.
    run_compose(*CATALOG_EXEC, "test", "-r", AUDIT_LOG)

    def lookup():
        offset = int(run_compose(*CATALOG_EXEC, "stat", "-c", "%s", AUDIT_LOG))
        evidence = inspect_tables(schema_url)
        show_table_audit(run_compose, offset)
        print(flush=True)
        return evidence

    traces = root / "traces"
    traces.mkdir(exist_ok=True)
    trace_path = traces / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json")
    print(f"Running the OpenRouter agent against {endpoint} …", flush=True)
    record(trace_path, "openrouter", lookup=lookup)
    print(f"\nSaved {trace_path.relative_to(root) if Path.cwd() == root else trace_path}")


def role_grant(kind, name, privilege):
    return {"type": kind, "fullName": name, "privileges": [{"name": privilege, "condition": "ALLOW"}]}


def show_access(schema, table, expected_status, *, token=None):
    caller = "sales-agent" if token else "no token"
    req = Request(f"{schema}/tables/{table}", headers={"Accept": "application/vnd.gravitino.v1+json"})
    if token:
        req.add_unredirected_header("Authorization", f"Bearer {token}")
    try:
        with urlopen(req, timeout=20) as response:
            status = response.status
            if status == expected_status == 200:
                result = json.load(response)["table"]
    except HTTPError as error:
        status = error.code
        error.close()
    if status != expected_status:
        raise RuntimeError(f"{caller} loading sales.{table}: expected HTTP {expected_status}, got HTTP {status}.")
    detail = HTTPStatus(status).phrase
    if status == 200:
        column = {"transactions": "customer_id", "accounts": "account_id"}[table]
        comment = next((c.get("comment") for c in result["columns"] if c["name"] == column), None)
        if result["name"] != table or not comment:
            raise RuntimeError(f"The catalog response is missing the definition of sales.{table}.{column}.")
        detail = comment
    print(f"HTTP {status}  {caller:12}  sales.{table:14}  {detail}", flush=True)


def access_demo():
    from access import access_stack

    with access_stack(compose_command()) as (base, admin, agent, run_compose):
        lake = base + "/api/metalakes/meetup"
        schema = lake + "/catalogs/commerce/schemas/sales"
        register(base, bearer=admin)
        # Load source objects so they are available as grant targets before the first agent request.
        inspect_tables(schema, bearer=admin)
        request(lake + "/users", {"name": "sales-agent"}, bearer=admin)
        role = {"name": "sales-reader", "properties": {}, "securableObjects": [
            role_grant("CATALOG", "commerce", "USE_CATALOG"),
            role_grant("SCHEMA", "commerce.sales", "USE_SCHEMA"),
            role_grant("TABLE", "commerce.sales.transactions", "SELECT_TABLE"),
        ]}
        request(lake + "/roles", role, bearer=admin)
        request(lake + "/permissions/users/sales-agent/grant", {"roleNames": ["sales-reader"]},
                bearer=admin, method="PUT")
        offset = int(run_compose(*CATALOG_EXEC, "stat", "-c", "%s", AUDIT_LOG))

        print("\nKeycloak issued a token for sales-agent. Its sales-reader role can inspect transactions.")
        show_access(schema, "transactions", 401)
        show_access(schema, "transactions", 200, token=agent)
        show_access(schema, "accounts", 403, token=agent)

        request(lake + "/permissions/roles/sales-reader/table/commerce.sales.accounts/grant",
                {"privileges": [{"name": "SELECT_TABLE", "condition": "ALLOW"}]}, bearer=admin, method="PUT")
        print("\nworkshop-admin granted SELECT_TABLE on sales.accounts. Retrying with the same token.")
        show_access(schema, "accounts", 200, token=agent)
        print("\nGravitino audit log for sales-agent", flush=True)
        if not show_table_audit(run_compose, offset, principal="sales-agent"):
            raise RuntimeError("The access demo could not verify both authenticated table reads in the audit log.")
    print("\nRemoved the access demo’s temporary containers.")


def replay(path):
    trace = json.loads(path.read_text())
    print(f"Recorded {trace['recorded_at']} using {trace['model']}")
    for message in trace["messages"]:
        print(f"\n[{message['role']}]")
        if message.get("tool_calls"):
            print(json.dumps(message["tool_calls"], indent=2))
        if message["role"] == "tool":
            print(json.dumps(json.loads(message["content"]), indent=2))
        else:
            print(message.get("content") or "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(prog="workshop", description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("register")
    commands.add_parser("inspect")
    commands.add_parser("demo", help="Run the local OpenRouter agent and display new table audit records")
    logs = commands.add_parser("logs", help="Follow live Gravitino audit events across both demos")
    logs.add_argument("--server", action="store_true", help="Include Gravitino server messages")
    commands.add_parser("access-demo", help="Run the local Keycloak sign-in and Gravitino permission demo")
    agent = commands.add_parser("agent")
    agent.add_argument("trace", type=Path, help="New JSON file for the decision trace")
    agent.add_argument("--provider", choices=DEFAULT_MODELS, default="ollama", help="Model service (default: ollama)")
    agent.add_argument("--model", help="Override the provider's default model")
    commands.add_parser("replay").add_argument("trace", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "register":
            register()
            print("Registered catalog. Run workshop inspect to see the column definitions.")
        elif args.action == "inspect":
            print(json.dumps(inspect_tables(), indent=2))
        elif args.action == "demo":
            demo()
        elif args.action == "logs":
            follow_logs(include_server=args.server)
        elif args.action == "access-demo":
            access_demo()
        elif args.action == "agent":
            record(args.trace, args.provider, args.model)
        else:
            replay(args.trace)
    except HTTPError as error:
        sys.exit(f"HTTP {error.code} from {error.url}: {error.read().decode()[:800]}")
    except (URLError, OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))

#!/usr/bin/env python3
"""External commandline E2E test suite for Blazium JustAMCP HTTP/SSE/CLI flows.

Usage:
    python scripts/test_mcp_cli_flows.py --blazium-exe <path> --project-dir <path>
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import http.client
import json
import socket
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path
from typing import IO, Any


def find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def is_port_open(host: str, port: int, timeout: float = 0.25) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_log_tail(log_file: IO[bytes] | None) -> str:
    if log_file is None:
        return ""
    try:
        log_file.flush()
        log_file.seek(0)
        return log_file.read().decode("utf-8", "replace")[-2000:]
    except OSError:
        return ""


def wait_for_server(
    port: int,
    proc: subprocess.Popen[bytes],
    timeout: float = 120.0,
    log_file: IO[bytes] | None = None,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(
                f"Blazium exited prematurely with code {proc.returncode}\n"
                f"OUTPUT:\n{_read_log_tail(log_file)}"
            )
        if is_port_open("127.0.0.1", port, timeout=0.3):
            return
        time.sleep(0.25)
    raise TimeoutError(
        f"Timed out waiting for MCP server on 127.0.0.1:{port}\n"
        f"OUTPUT:\n{_read_log_tail(log_file)}"
    )


def stop_proc(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def http_request(
    port: int,
    method: str,
    path: str,
    headers: dict[str, str] | None = None,
    body: bytes | str | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        hdrs = dict(headers or {})
        if isinstance(body, str):
            body_bytes = body.encode("utf-8")
        else:
            body_bytes = body
        conn.request(method, path, body=body_bytes, headers=hdrs)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, data
    finally:
        conn.close()


def parse_sse_json_messages(raw: bytes) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    text = raw.decode("utf-8", errors="replace")
    data_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("data:"):
            data_lines.append(line[5:].strip())
        elif line.strip() == "":
            if data_lines:
                payload = "\n".join(data_lines)
                data_lines.clear()
                try:
                    obj = json.loads(payload)
                    if isinstance(obj, dict):
                        messages.append(obj)
                except json.JSONDecodeError:
                    pass
    if data_lines:
        payload = "\n".join(data_lines)
        try:
            obj = json.loads(payload)
            if isinstance(obj, dict):
                messages.append(obj)
        except json.JSONDecodeError:
            pass
    return messages


def mcp_post(
    port: int,
    payload: dict[str, Any],
    *,
    session_id: str | None = None,
    accept: str = "application/json, text/event-stream",
    extra_headers: dict[str, str] | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict[str, str], dict[str, Any] | None, bytes]:
    headers: dict[str, str] = {
        "Content-Type": "application/json",
        "Accept": accept,
        "MCP-Protocol-Version": "2025-03-26",
    }
    if session_id:
        headers["MCP-Session-Id"] = session_id
    if extra_headers:
        headers.update(extra_headers)
    status, resp_headers, raw = http_request(
        port, "POST", "/mcp", headers=headers, body=json.dumps(payload), timeout=timeout
    )
    ctype = resp_headers.get("content-type", "")
    parsed: dict[str, Any] | None = None
    if "text/event-stream" in ctype:
        msgs = parse_sse_json_messages(raw)
        if msgs:
            parsed = msgs[-1]
    elif raw.strip():
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
            if isinstance(obj, dict):
                parsed = obj
        except json.JSONDecodeError:
            parsed = None
    return status, resp_headers, parsed, raw


def initialize_session(
    port: int,
    *,
    extra_headers: dict[str, str] | None = None,
    accept: str = "application/json, text/event-stream",
) -> tuple[str, dict[str, Any]]:
    status, headers, parsed, raw = mcp_post(
        port,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "test_mcp_cli_flows", "version": "1.0"},
            },
        },
        accept=accept,
        extra_headers=extra_headers,
    )
    assert status == 200, f"initialize failed: status={status} raw={raw!r}"
    assert parsed and "result" in parsed, f"initialize missing result: {parsed!r}"
    sid = headers.get("mcp-session-id", "")
    assert sid, f"initialize missing MCP-Session-Id header: {headers!r}"

    # Send notifications/initialized
    n_status, _, _, n_raw = mcp_post(
        port,
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        session_id=sid,
        accept=accept,
        extra_headers=extra_headers,
    )
    assert n_status in (200, 202, 204), f"notifications/initialized failed: {n_status} {n_raw!r}"
    return sid, parsed


def extract_tool_json(parsed: dict[str, Any] | None) -> dict[str, Any]:
    assert parsed and "result" in parsed, f"tool call missing result: {parsed!r}"
    res = parsed["result"]
    if isinstance(res, dict) and "structuredContent" in res and isinstance(res["structuredContent"], dict):
        return res["structuredContent"]
    content = res.get("content", []) if isinstance(res, dict) else []
    for item in content:
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                obj = json.loads(item["text"])
                if isinstance(obj, dict):
                    return obj
            except json.JSONDecodeError:
                pass
    return res if isinstance(res, dict) else {}


def test_help_flags(blazium_exe: Path) -> None:
    print("[TEST] --help lists all JustAMCP CLI flags")
    proc = subprocess.run(
        [str(blazium_exe), "--help"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=30,
        check=False,
    )
    text = proc.stdout.decode("utf-8", errors="replace")
    required_flags = [
        "--enable-mcp",
        "--mcp-port",
        "--mcp-client-id",
        "--mcp-client-secret",
        "--enable-mcp-game-control",
        "--disable-game-mcp",
        "--mcp-game-port",
        "--mcp-protocol-version",
    ]
    missing = [f for f in required_flags if f not in text]
    assert not missing, f"--help missing JustAMCP flags: {missing}"


def test_default_editor_flows(blazium_exe: Path, project_dir: Path) -> None:
    port = find_free_port()
    game_port = find_free_port()
    cid = "ci_default_id"
    csec = "ci_default_secret"
    auth_hdrs = {"X-Client-Id": cid, "X-Client-Secret": csec}
    print(f"[TEST] Launching headless editor on MCP port={port}, game_port={game_port}")
    log_file = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        [
            str(blazium_exe),
            "--headless",
            "--editor",
            "--path",
            str(project_dir),
            "--enable-mcp",
            "--mcp-port",
            str(port),
            "--mcp-game-port",
            str(game_port),
            "--mcp-client-id",
            cid,
            "--mcp-client-secret",
            csec,
        ],
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_for_server(port, proc, timeout=120.0, log_file=log_file)
        # Allow editor plugin + headless executor wiring to finish its initial frame.
        time.sleep(1.5)

        # 1. Port 6507 editor hint skip
        print("[TEST] Editor mode does NOT bind raw TCP game port")
        assert not is_port_open("127.0.0.1", game_port, timeout=0.3), (
            f"Editor unexpectedly bound raw TCP game port {game_port}"
        )

        # 2. Exact bug-report Streamable HTTP SSE flow (must reach clean EOF without hanging)
        print("[TEST] Streamable HTTP SSE tools/list + tools/call reaches clean EOF")
        sid, _ = initialize_session(port, accept="application/json, text/event-stream", extra_headers=auth_hdrs)
        st, _, parsed_list, raw_list = mcp_post(
            port,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            session_id=sid,
            accept="application/json, text/event-stream",
            extra_headers=auth_hdrs,
            timeout=15.0,
        )
        assert st == 200 and parsed_list and "result" in parsed_list, f"tools/list failed: {st} {raw_list!r}"
        tools = parsed_list["result"].get("tools", [])
        assert len(tools) >= 100, f"Expected full editor tool catalog, got {len(tools)}"

        st, hdrs, parsed_call, raw_call = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "blazium_get_project_info", "arguments": {}},
            },
            session_id=sid,
            accept="application/json, text/event-stream",
            extra_headers=auth_hdrs,
            timeout=15.0,
        )
        assert st == 200, f"SSE tools/call failed: {st} {raw_call!r}"
        assert parsed_call and "result" in parsed_call, f"SSE tools/call missing result: {parsed_call!r}"

        # 3. Headless single-execution verification (probe must increment by 1, not 2)
        print("[TEST] Headless --editor --enable-mcp executes each tool call exactly once")
        st, _, parsed_reset, _ = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "blazium_agent_probe_reset", "arguments": {}},
            },
            session_id=sid,
            extra_headers=auth_hdrs,
        )
        assert st == 200 and parsed_reset and "result" in parsed_reset
        st, _, parsed_inc, _ = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "blazium_agent_probe_increment", "arguments": {}},
            },
            session_id=sid,
            extra_headers=auth_hdrs,
        )
        assert st == 200 and parsed_inc and "result" in parsed_inc
        st, _, parsed_val, _ = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {"name": "blazium_agent_probe_value", "arguments": {}},
            },
            session_id=sid,
            extra_headers=auth_hdrs,
        )
        assert st == 200
        val_obj = extract_tool_json(parsed_val)
        assert int(val_obj.get("value", -1)) == 1, f"Expected probe value 1 (single exec), got {val_obj!r}"

        # 4. JSON-RPC ID reuse across sessions AND within the same session
        print("[TEST] JSON-RPC ID reuse across sessions and within same session")
        sid_b, _ = initialize_session(port, accept="application/json, text/event-stream", extra_headers=auth_hdrs)
        for label, s in [("session A id=1", sid), ("session B id=1", sid_b), ("session A repeat id=1", sid)]:
            st, _, p, raw = mcp_post(
                port,
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "blazium_get_project_info", "arguments": {}},
                },
                session_id=s,
                extra_headers=auth_hdrs,
                timeout=15.0,
            )
            assert st == 200 and p and "result" in p, f"ID reuse failed ({label}): {st} {raw!r}"

        # 5. Plain HTTP JSON (Accept: application/json) async tool completion
        print("[TEST] Plain HTTP Accept: application/json tools/call completes with 200 JSON")
        st, hdrs, parsed_json, raw_json = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {"name": "blazium_get_project_info", "arguments": {}},
            },
            session_id=sid,
            accept="application/json",
            extra_headers=auth_hdrs,
            timeout=15.0,
        )
        assert st == 200, f"Plain HTTP tools/call failed: {st} {raw_json!r}"
        assert "application/json" in hdrs.get("content-type", ""), f"Unexpected Content-Type: {hdrs!r}"
        assert parsed_json and "result" in parsed_json, f"Plain HTTP missing result: {parsed_json!r}"

        # 6. Client disconnect mid-tool & subsequent recovery
        print("[TEST] Abrupt client disconnect during tools/call does not jam queue")
        raw_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        disc_body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 30,
                "method": "tools/call",
                "params": {"name": "blazium_get_project_info", "arguments": {}},
            }
        ).encode("utf-8")
        raw_req = (
            f"POST /mcp HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            f"Content-Type: application/json\r\n"
            f"Accept: application/json, text/event-stream\r\n"
            f"MCP-Session-Id: {sid}\r\n"
            f"MCP-Protocol-Version: 2025-03-26\r\n"
            f"X-Client-Id: {cid}\r\n"
            f"X-Client-Secret: {csec}\r\n"
            f"Content-Length: {len(disc_body)}\r\n"
            f"\r\n"
        ).encode("ascii") + disc_body
        raw_sock.sendall(raw_req)
        raw_sock.close()
        time.sleep(0.25)

        st, _, parsed_rec, raw_rec = mcp_post(
            port,
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {"name": "blazium_get_project_info", "arguments": {}},
            },
            session_id=sid,
            extra_headers=auth_hdrs,
            timeout=15.0,
        )
        assert st == 200 and parsed_rec and "result" in parsed_rec, f"Post-disconnect recovery failed: {st} {raw_rec!r}"

        # 7. GET /mcp SSE stream + Last-Event-ID replay
        print("[TEST] GET /mcp SSE stream and Last-Event-ID replay")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
        conn.request(
            "GET",
            "/mcp",
            headers={
                "Accept": "text/event-stream",
                "MCP-Session-Id": sid,
                "MCP-Protocol-Version": "2025-03-26",
                **auth_hdrs,
            },
        )
        resp = conn.getresponse()
        assert resp.status == 200, f"GET /mcp failed: {resp.status}"
        conn.close()

        conn2 = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
        conn2.request(
            "GET",
            "/mcp",
            headers={
                "Accept": "text/event-stream",
                "MCP-Session-Id": sid,
                "MCP-Protocol-Version": "2025-03-26",
                "Last-Event-ID": "0",
                **auth_hdrs,
            },
        )
        resp2 = conn2.getresponse()
        assert resp2.status == 200, f"GET /mcp with Last-Event-ID failed: {resp2.status}"
        conn2.close()

        # 8. CORS, Origin, Host, OAuth discovery, and Chunked body rejection
        print("[TEST] CORS headers, Origin/Host rejection, OAuth discovery, chunked 501")
        opt_st, opt_hdrs, _ = http_request(port, "OPTIONS", "/mcp", headers={"Origin": "http://localhost"})
        assert opt_st in (200, 204), f"OPTIONS /mcp failed: {opt_st}"
        allow_hdrs = opt_hdrs.get("access-control-allow-headers", "")
        assert "X-Client-Id" in allow_hdrs and "X-Client-Secret" in allow_hdrs, (
            f"CORS missing X-Client-Id/X-Client-Secret: {allow_hdrs!r}"
        )

        evil_origin_st, _, _, _ = mcp_post(
            port,
            {"jsonrpc": "2.0", "id": 40, "method": "ping", "params": {}},
            session_id=sid,
            extra_headers={"Origin": "https://evil.example", **auth_hdrs},
        )
        assert evil_origin_st == 403, f"Untrusted Origin should return 403, got {evil_origin_st}"

        # Untrusted Host header
        bad_host_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        bad_host_sock.sendall(
            f"POST /mcp HTTP/1.1\r\nHost: evil.example:{port}\r\nContent-Length: 2\r\n\r\n{{}}".encode("ascii")
        )
        bad_host_resp = bad_host_sock.recv(1024).decode("ascii", errors="replace")
        bad_host_sock.close()
        assert "403" in bad_host_resp.splitlines()[0], f"Untrusted Host should return 403, got {bad_host_resp!r}"

        # Transfer-Encoding: chunked should return 501 Not Implemented cleanly (never hang)
        chunk_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        chunk_sock.sendall(
            f"POST /mcp HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nTransfer-Encoding: chunked\r\n\r\n0\r\n\r\n".encode("ascii")
        )
        chunk_resp = chunk_sock.recv(1024).decode("ascii", errors="replace")
        chunk_sock.close()
        assert "501" in chunk_resp.splitlines()[0], f"Chunked request should return 501, got {chunk_resp!r}"

        # OAuth discovery endpoints
        for well_known in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server"):
            wk_st, _, wk_body = http_request(port, "GET", well_known)
            assert wk_st == 200, f"{well_known} returned {wk_st}"
            json.loads(wk_body.decode("utf-8"))

        # 9. DELETE /mcp Origin check + session termination
        print("[TEST] DELETE /mcp rejects untrusted Origin and terminates valid session")
        del_bad_st, _, _ = http_request(
            port,
            "DELETE",
            "/mcp",
            headers={"MCP-Session-Id": sid_b, "Origin": "https://evil.example", **auth_hdrs},
        )
        assert del_bad_st == 403, f"DELETE /mcp with untrusted Origin should return 403, got {del_bad_st}"

        del_ok_st, _, _ = http_request(port, "DELETE", "/mcp", headers={"MCP-Session-Id": sid_b, **auth_hdrs})
        assert del_ok_st in (200, 204), f"DELETE /mcp failed: {del_ok_st}"

        stale_st, _, _, _ = mcp_post(
            port,
            {"jsonrpc": "2.0", "id": 50, "method": "ping", "params": {}},
            session_id=sid_b,
            extra_headers=auth_hdrs,
        )
        assert stale_st in (400, 404), f"Terminated session should be rejected (400/404), got {stale_st}"

        # 10. Legacy /sse + /message endpoint compatibility
        print("[TEST] Legacy /sse + /message compatibility")
        sse_sock = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        sse_sock.sendall(
            f"GET /sse HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nAccept: text/event-stream\r\nX-Client-Id: {cid}\r\nX-Client-Secret: {csec}\r\n\r\n".encode("ascii")
        )
        sse_buf = b""
        deadline = time.monotonic() + 5.0
        endpoint_path = ""
        while time.monotonic() < deadline:
            chunk = sse_sock.recv(4096)
            if not chunk:
                break
            sse_buf += chunk
            text = sse_buf.decode("utf-8", errors="replace")
            for line in text.splitlines():
                if line.startswith("data:") and "/message" in line:
                    endpoint_path = line[5:].strip()
                    break
            if endpoint_path:
                break
        sse_sock.close()
        assert endpoint_path.startswith("/message"), f"Legacy /sse did not advertise /message endpoint: {sse_buf!r}"
        msg_st, _, _ = http_request(
            port,
            "POST",
            endpoint_path,
            headers={"Content-Type": "application/json", **auth_hdrs},
            body=json.dumps({"jsonrpc": "2.0", "id": 60, "method": "ping", "params": {}}),
        )
        assert msg_st in (200, 202), f"Legacy POST {endpoint_path} failed: {msg_st}"
    finally:
        stop_proc(proc)


def test_oauth_cli_and_no_project_godot_leak(blazium_exe: Path, project_dir: Path) -> None:
    project_godot = project_dir / "project.godot"
    before_hash = sha256_file(project_godot)
    port = find_free_port()
    cid = "ci_transient_client_id"
    csec = "ci_transient_client_secret_value"

    print(f"[TEST] OAuth 3-header matrix + project.godot non-mutation on port={port}")
    log_file = tempfile.TemporaryFile()
    proc = subprocess.Popen(
        [
            str(blazium_exe),
            "--headless",
            "--editor",
            "--path",
            str(project_dir),
            "--enable-mcp",
            "--mcp-port",
            str(port),
            "--mcp-client-id",
            cid,
            "--mcp-client-secret",
            csec,
        ],
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )
    try:
        wait_for_server(port, proc, timeout=120.0, log_file=log_file)
        time.sleep(1.0)

        # Unauthenticated request must return 401
        unauth_st, _, _, _ = mcp_post(
            port,
            {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}},
        )
        assert unauth_st == 401, f"Unauthenticated POST /mcp should return 401, got {unauth_st}"

        # Invalid credentials must return 401
        bad_st, _, _, _ = mcp_post(
            port,
            {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}},
            extra_headers={"X-Client-Id": cid, "X-Client-Secret": "wrong"},
        )
        assert bad_st == 401, f"Invalid X-Client-Secret should return 401, got {bad_st}"

        # 1. X-Client-Id + X-Client-Secret
        sid1, _ = initialize_session(port, extra_headers={"X-Client-Id": cid, "X-Client-Secret": csec})
        assert sid1

        # 2. HTTP Basic Auth
        basic_val = base64.b64encode(f"{cid}:{csec}".encode("utf-8")).decode("ascii")
        sid2, _ = initialize_session(port, extra_headers={"Authorization": f"Basic {basic_val}"})
        assert sid2

        # 3. OAuth /oauth/token -> Bearer token
        form = urllib.parse.urlencode(
            {"grant_type": "client_credentials", "client_id": cid, "client_secret": csec}
        )
        tok_st, _, tok_body = http_request(
            port,
            "POST",
            "/oauth/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            body=form,
        )
        assert tok_st == 200, f"POST /oauth/token failed: {tok_st} {tok_body!r}"
        tok_json = json.loads(tok_body.decode("utf-8"))
        access_token = tok_json.get("access_token", "")
        assert access_token, f"/oauth/token missing access_token: {tok_json!r}"

        sid3, _ = initialize_session(port, extra_headers={"Authorization": f"Bearer {access_token}"})
        assert sid3
    finally:
        stop_proc(proc)

    after_hash = sha256_file(project_godot)
    text = project_godot.read_text(encoding="utf-8", errors="replace")
    assert cid not in text and csec not in text, "CLI OAuth secrets leaked into project.godot!"
    assert before_hash == after_hash, "project.godot was mutated by transient --mcp-client-id/--mcp-client-secret!"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blazium-exe", required=True, type=Path)
    parser.add_argument("--project-dir", required=True, type=Path)
    args = parser.parse_args()

    if not args.blazium_exe.is_file():
        print(f"error: blazium exe not found: {args.blazium_exe}", file=sys.stderr)
        return 1
    if not (args.project_dir / "project.godot").is_file():
        print(f"error: project.godot not found in: {args.project_dir}", file=sys.stderr)
        return 1

    test_help_flags(args.blazium_exe)
    test_default_editor_flows(args.blazium_exe, args.project_dir)
    test_oauth_cli_and_no_project_godot_leak(args.blazium_exe, args.project_dir)

    print("ALL JUSTAMCP CLI E2E FLOWS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

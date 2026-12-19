import json
import os
import socket
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from homelab_status.checks import check_dns, check_http, check_tailscale


def http_server(status=200, body=b"pong"):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
    return server, "http://127.0.0.1:%d/x" % server.server_address[1]


def stop_http(server):
    server.shutdown()
    server.server_close()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class HangingServer:
    """Acepta conexiones y no responde nunca."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            self.conns.append(conn)

    def close(self):
        self.sock.close()
        for c in self.conns:
            c.close()


class DripServer:
    """Responde 200 y envia un byte cada `gap` segundos, sin terminar nunca el cuerpo."""

    def __init__(self, gap=0.3):
        self.gap = gap
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        self.stop = threading.Event()
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while not self.stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._drip, args=(conn,), daemon=True).start()

    def _drip(self, conn):
        try:
            conn.recv(4096)
            conn.sendall(b"HTTP/1.0 200 OK\r\nContent-Length: 100000\r\n\r\n")
            while not self.stop.is_set():
                conn.sendall(b"x")
                time.sleep(self.gap)
        except OSError:
            pass
        finally:
            conn.close()

    def close(self):
        self.stop.set()
        self.sock.close()


class HttpCheckTests(unittest.TestCase):
    def test_http_ok_when_body_matches(self):
        server, url = http_server(200, b'{"res":"pong"}')
        self.addCleanup(stop_http, server)
        self.assertTrue(check_http(url, "pong"))

    def test_http_down_on_wrong_body_even_if_200(self):
        server, url = http_server(200, b"<html>Bad gateway page</html>")
        self.addCleanup(stop_http, server)
        self.assertFalse(check_http(url, "pong"))

    def test_http_down_on_500(self):
        server, url = http_server(500, b"pong")
        self.addCleanup(stop_http, server)
        self.assertFalse(check_http(url, "pong"))

    def test_http_down_on_connection_refused(self):
        self.assertFalse(check_http("http://127.0.0.1:%d/x" % free_port(), "pong"))

    def test_http_returns_within_timeout_when_server_hangs(self):
        hang = HangingServer()
        self.addCleanup(hang.close)
        start = time.monotonic()
        ok = check_http("http://127.0.0.1:%d/x" % hang.port, "pong", timeout=0.5)
        self.assertFalse(ok)
        self.assertLess(time.monotonic() - start, 1.5)


class DripCheckTests(unittest.TestCase):
    def test_http_down_when_server_drips_bytes_slowly(self):
        drip = DripServer(gap=0.3)
        self.addCleanup(drip.close)
        start = time.monotonic()
        ok = check_http("http://127.0.0.1:%d/x" % drip.port, "pong", timeout=1.0)
        self.assertFalse(ok)
        self.assertLess(time.monotonic() - start, 2.5)


def dns_server(rcode=0, answers=1, wrong_id=False, silent=False):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(5)

    def serve():
        try:
            data, addr = sock.recvfrom(512)
        except OSError:
            return
        if silent:
            return
        qid = struct.unpack("!H", data[:2])[0]
        if wrong_id:
            qid = (qid + 1) & 0xFFFF
        flags = 0x8180 | rcode
        resp = struct.pack("!HHHHHH", qid, flags, 1, answers, 0, 0) + data[12:]
        for _ in range(answers):
            resp += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + bytes([1, 2, 3, 4])
        sock.sendto(resp, addr)

    threading.Thread(target=serve, daemon=True).start()
    return sock, sock.getsockname()[1]


class DnsCheckTests(unittest.TestCase):
    def run_check(self, **kwargs):
        sock, port = dns_server(**kwargs)
        self.addCleanup(sock.close)
        return check_dns("127.0.0.1", "example.com", timeout=0.5, port=port)

    def test_dns_ok_with_fake_server_answering_a_record(self):
        self.assertTrue(self.run_check())

    def test_dns_down_on_nxdomain(self):
        self.assertFalse(self.run_check(rcode=3, answers=0))

    def test_dns_down_on_empty_answer(self):
        self.assertFalse(self.run_check(answers=0))

    def test_dns_down_on_mismatched_id(self):
        self.assertFalse(self.run_check(wrong_id=True))

    def test_dns_down_on_silence(self):
        self.assertFalse(self.run_check(silent=True))


class TailscaleCheckTests(unittest.TestCase):
    def fake_exe(self, output, exit_code=0):
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        path = os.path.join(d, "tailscale")
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!%s\nimport sys\nsys.stdout.write(%r)\nsys.exit(%d)\n"
                    % (sys.executable, output, exit_code))
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def test_tailscale_running(self):
        exe = self.fake_exe(json.dumps({"BackendState": "Running"}))
        self.assertTrue(check_tailscale(exe))

    def test_tailscale_stopped(self):
        exe = self.fake_exe(json.dumps({"BackendState": "Stopped"}))
        self.assertFalse(check_tailscale(exe))

    def test_tailscale_missing_exe_is_false(self):
        self.assertFalse(check_tailscale("/no/existe/tailscale"))

    def test_tailscale_garbage_output_is_false(self):
        self.assertFalse(check_tailscale(self.fake_exe("esto no es json")))

    def test_tailscale_nonzero_exit_is_false(self):
        exe = self.fake_exe(json.dumps({"BackendState": "Running"}), exit_code=1)
        self.assertFalse(check_tailscale(exe))


if __name__ == "__main__":
    unittest.main()

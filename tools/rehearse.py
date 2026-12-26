"""Exercise a checked portal and restore a pinned Git tree over local HTTP."""

import argparse
import json
import re
import shutil
import subprocess
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from tools.bundle import stage


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        content = self.server.active.get(self.path)
        if content is None:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, *args):
        pass


def tree(commit):
    git = shutil.which("git")
    if not git or not re.fullmatch("[a-f0-9]{40}", commit):
        raise ValueError("Supply the full reviewed commit SHA")
    sha = (
        subprocess.check_output([git, "rev-parse", "--verify", commit])  # noqa: S603
        .decode()
        .strip()
    )
    entries = subprocess.check_output([git, "ls-tree", "-r", sha, "docs"]).decode().splitlines()  # noqa: S603
    result = {}
    with subprocess.Popen(  # noqa: S603
        [git, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    ) as process:
        for line in entries:
            meta, name = line.split("\t")
            if not re.fullmatch(r"docs/[a-zA-Z0-9_./-]+", name) or ".." in name or "//" in name:
                raise ValueError("Unexpected site path")
            if name.endswith(".md"):
                continue
            process.stdin.write((meta.split()[-1] + "\n").encode())
            process.stdin.flush()
            size = int(process.stdout.readline().split()[-1])
            result[name[5:]] = process.stdout.read(size)
            process.stdout.read(1)
        process.stdin.close()
    return result


def rehearse(bundle, sha, prior, candidate):
    trusted = tree(prior)
    target = tree(candidate)
    with TemporaryDirectory() as folder:
        new = Path(folder) / "candidate"
        stage(bundle, sha, new)
        staged = {
            p.relative_to(new).as_posix(): p.read_bytes() for p in new.rglob("*") if p.is_file()
        }
        if staged != target:
            raise ValueError("Bundle differs from reviewed Git tree")
        if missing := trusted.keys() - target.keys():
            raise ValueError(f"Missing legacy routes {sorted(missing)}")
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                for label, active, expected in [
                    ("old", trusted, trusted),
                    ("candidate", staged, target),
                    ("rollback", trusted, trusted),
                ]:
                    endpoints = (
                        "index.html",
                        "data/opportunities.json",
                        "data/status.json",
                        "calendar.ics",
                        "feed.xml",
                    )
                    server.active = {"/" + key: active[key] for key in endpoints}
                    for name in endpoints:
                        conn = HTTPConnection(*server.server_address, timeout=5)
                        conn.request("GET", "/" + name)
                        response = conn.getresponse()
                        if response.status != 200 or response.read() != expected[name]:
                            raise ValueError(name)
                        conn.close()
                    print(
                        label,
                        len(json.loads(expected["data/opportunities.json"])["items"]),
                        "records",
                        len(expected),
                        "files",
                    )
            finally:
                server.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("sha256")
    parser.add_argument("prior")
    parser.add_argument("candidate")
    args = parser.parse_args()
    rehearse(args.bundle, args.sha256, args.prior, args.candidate)

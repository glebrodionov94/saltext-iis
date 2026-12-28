"""Opt-in single pool lifecycle through salt-call, in a private local test root."""

import argparse
import json
import os
import subprocess
import uuid
from pathlib import Path

import salt.config


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main(root, cli):
    root = root.resolve(strict=True)
    config = root / "conf" / "minion"
    opts = salt.config.minion_config(str(config))
    files = root / "files"
    require(opts["id"] == "iis-wheel-test" and opts["file_client"] == "local", "Not a lab minion")
    require([Path(p).resolve() for p in opts["file_roots"]["base"]] == [files], "Unexpected file roots")
    for key in ("cachedir", "log_file", "pki_dir", "extension_modules", "sock_dir"):
        require(Path(opts[key]).resolve().is_relative_to(root), "Expected isolated " + key)
    host = Path(os.environ["SystemRoot"]) / "System32/inetsrv/config/applicationHost.config"
    name = "IISProbe" + uuid.uuid4().hex
    path = files / (name + ".sls")

    def call(*args):
        proc = subprocess.run(
            [str(cli), "--local", "-c", str(config.parent), "--retcode-passthrough", "--out=json", *args],
            capture_output=True, timeout=120, check=True,
        )
        return json.loads(proc.stdout)["local"]

    def stamp():
        return host.stat().st_mtime_ns, host.read_bytes()

    def stage(preview, expected):
        before = stamp()
        rows = call("state.apply", name, f"test={preview}")
        require(isinstance(rows, dict) and len(rows) == 1, "Expected one state")
        result = next(iter(rows.values()))
        require(result["name"] == name and result["__id__"] == name, "Wrong state identity")
        require(result["result"] is (None if preview and expected else True), "Unexpected result")
        require(bool(result["changes"]) == expected, "Unexpected changes")
        if preview or not expected:
            require(stamp() == before, "Unexpected configuration write")
        print("preview" if preview else "apply", "change" if expected else "unchanged")

    def lifecycle(target):
        setting = "\n    - settings: {queue_length: 1271, auto_start: false}" if target == "present" else " []"
        path.write_text(f"{name}:\n  iis_apppool.{target}:{setting}\n", encoding="utf-8")
        require(name in call("state.show_sls", name), "SLS did not render")
        stage(True, True)
        stage(False, True)
        actual = call("iis_apppool.get", name)
        if target == "present":
            require(actual["settings"]["queue_length"] == 1271, "Failed readback")
            require(actual["settings"]["auto_start"] is False, "Failed auto_start readback")
        else:
            require(actual is None, "Pool was not removed")
        stage(True, False)
        stage(False, False)

    require(call("iis_apppool.get", name) is None and not path.exists(), "Resource collision")
    print("Disposable pool:", name, flush=True)
    lifecycle("present")
    lifecycle("absent")
    path.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("salt_call", type=Path)
    parser.add_argument("--allow-disposable-pool", required=True, action="store_true")
    args = parser.parse_args()
    main(args.root, args.salt_call.resolve(strict=True))
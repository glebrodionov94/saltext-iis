"""Opt-in live IIS test on two pre-seeded, disposable applications."""

import argparse
import os
import re
import uuid
import xml.etree.ElementTree as ET
from importlib.metadata import distribution
from pathlib import Path


APPS = ("/one", "/two")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def loader(root):
    import salt.config
    import salt.loader
    import saltext.iis.utils.backend as backend

    wheel = distribution("saltext-iis")
    require(Path(backend.__file__).samefile(wheel.locate_file("saltext/iis/utils/backend.py")),
            "Expected installed wheel, not source")
    config = root / "conf/minion"
    require(config.is_file() and config.resolve().is_relative_to(root), "Missing private config")
    opts = salt.config.minion_config(str(config))
    require(opts["id"] == "iis-wheel-test" and opts["file_client"] == "local", "Not a lab minion")
    for key in ("root_dir", "cachedir", "pki_dir", "sock_dir", "log_file", "extension_modules"):
        require(Path(opts[key]).resolve().is_relative_to(root), "Expected isolated " + key)
    for key in ("file_roots", "pillar_roots"):
        roots = opts[key]
        require(set(roots) == {"base"} and roots["base"] and all(
            Path(path).resolve().is_relative_to(root) for path in roots["base"]
        ), "Expected isolated " + key)
    opts["grains"] = salt.loader.grains(opts)
    return salt.loader.minion_mods(opts, utils=salt.loader.utils(opts))


def fixtures(ex, site):
    row = ex["iis_site.get"](site)
    require(row and row["site"] == site and row["runtime_state"] == "Stopped", "Expected stopped lab site")
    require(row["settings"].get("server_auto_start") is False, "Disable lab site automatic startup")
    bindings = row["relations"].get("bindings")
    require(bindings and all(
        item.get("endpoint", {}).get("protocol") in ("http", "https")
        and item["endpoint"].get("ip_address") in ("127.0.0.1", "::1")
        and type(item["endpoint"].get("port")) is int and 1 <= item["endpoint"]["port"] <= 65535
        for item in bindings
    ), "Use only explicit 127.0.0.1 or [::1] lab bindings")
    apps = ex["iis_application.list"](site)
    require(sorted(app["path"] for app in apps) == list(APPS), "Expected only /one and /two")
    files = {}
    for app in apps:
        directory = Path(app["settings"]["physical_path"])
        require(directory.is_absolute() and len(directory.drive) == 2, "Expected local application")
        path = directory / "web.config"
        require(path.is_file() and path.resolve() == path and path.stat().st_nlink == 1,
                "Expected dedicated web.config")
        files[app["path"]] = path
    require(len(set(files.values())) == 2, "Shared application directory")
    require(Path(os.path.expandvars(row["settings"]["root_application"]["physical_path"])).resolve() not in
            {path.parent for path in files.values()}, "Shared site directory")
    return files


def handlers(path):
    sections = ET.parse(path).findall("./system.webServer/handlers")
    require(len(sections) == 1, "Expected local handlers section")
    return list(sections[0])


def check_handler(path, original, name, dll, present):
    items = handlers(path)
    require([i for i, node in enumerate(items) if node.tag == "clear"] == [0],
            "Expected one leading clear")
    owned = [node for node in items if node.get("name") == name]
    require(len(owned) == int(present), "Unexpected handler count")
    require([(node.tag, node.attrib) for node in items[1:] if node not in owned] == original,
            "Local handlers changed")
    if present:
        expected = {"path": "*", "verb": "*", "modules": "IsapiModule", "scriptProcessor": dll}
        require(owned[0].tag == "add" and all(owned[0].get(k) == v for k, v in expected.items()),
                "Wrong handler mapping")


def check_restriction(host, name, dll, present):
    section = ET.parse(host).find("./system.webServer/security/isapiCgiRestriction")
    if section is None:
        require(not present, "Missing restriction section")
        return
    require(not section.get("configSource"), "Expected local restrictions")
    rows = [node for node in section.findall("add") if Path(node.get("path", "")) == Path(dll)]
    require(len(rows) == int(present), "Unexpected restriction count")
    if present:
        require(rows[0].get("allowed", "false").lower() == "false" and
                rows[0].get("description") == name, "Expected owned DENIED restriction")


def lifecycle(ex, files, target, fun, args, verify):
    def snapshot():
        return {key: (path.stat().st_mtime_ns, path.read_bytes()) for key, path in files.items()}

    for preview, change in ((True, True), (False, True), (True, False), (False, False)):
        before = snapshot()
        rows = ex["state.single"](fun, test=preview, **args)
        after = snapshot()
        for key in files:
            if preview or not change or key != target:
                require(before[key] == after[key], f"Unexpected write to {key} during {fun}")
        require(isinstance(rows, dict) and len(rows) == 1, "Expected one state return")
        row = next(iter(rows.values()))
        require(row["name"] == args["name"], "Wrong state identity")
        require(row["result"] is (None if preview and change else True), f"Unexpected {fun} result")
        require(isinstance(row["changes"], dict) and bool(row["changes"]) == change,
                f"Unexpected {fun} changes")
        if not preview and change:
            verify()
        print(target, fun, "preview" if preview else "apply", "change" if change else "no-op", flush=True)


def main(root, site, restrictions):
    ex = loader(root.resolve(strict=True))
    files = fixtures(ex, site)
    host = Path(os.environ["SystemRoot"]) / "System32/inetsrv/config/applicationHost.config"
    files["apphost"] = host
    name = "SaltIISProbe-" + uuid.uuid4().hex
    dlls = {app: str(root / name / (app[1:] + ".dll")) for app in APPS}
    require(not (root / name).exists(), "Fixture path collision")
    original = {}
    for app in APPS:
        items = handlers(files[app])
        require(items and all(node.tag == "add" and node.get("name", "").lower() != name.lower()
                              for node in items), "Seed local handlers without clear or remove")
        original[app] = [(node.tag, node.attrib) for node in items]
        if restrictions:
            check_restriction(host, name, dlls[app], False)
    print("Run identity:", name, flush=True)

    def run(app, present, restriction=False):
        require(fixtures(ex, site) == {key: files[key] for key in APPS}, "Fixture changed")
        dll = dlls[app]
        args = {"name": name}
        if restriction:
            target, module = "apphost", "iis_isapi_cgi"
            args.update(path=dll)
            if present:
                args.update(settings=dict(allowed=False, description=name))

            def verify():
                check_restriction(host, name, dll, present)
        else:
            target, module = app, "iis_handler"
            args.update(handler=name, scope=dict(site=site, application=app, configuration_scope="web_config"))
            if present:
                args.update(settings=dict(path="*", verb=["*"], modules=["IsapiModule"], script_processor=dll),
                            clear_inherited=True)

            def verify():
                check_handler(files[app], original[app], name, dll, present)
        if not present:
            if restriction:
                check_restriction(host, name, dll, True)
            else:
                check_handler(files[app], original[app], name, dll, True)
        action = "present" if present else "absent"
        lifecycle(ex, files, target, f"{module}.{action}", args, verify)

    for present in (True, False):
        for app in APPS:
            run(app, present)
    if restrictions:
        for app in APPS:
            run(app, True, restriction=True)
            run(app, False, restriction=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("root", type=Path, help="Absolute private lab root containing conf/minion")
    parser.add_argument("--site", required=True, help="Stopped SaltIISProbe site")
    parser.add_argument("--allow", required=True, action="store_true", help="Authorize live writes")
    parser.add_argument("--restrictions", action="store_true", help="Also test server-wide DENIED entries")
    options = parser.parse_args()
    if not re.fullmatch(r"SaltIISProbe[A-Za-z0-9_-]*", options.site):
        parser.error("Site must start with SaltIISProbe and use only lab-safe characters")
    if not options.root.is_absolute() or len(options.root.drive) != 2 or not options.root.name:
        parser.error("Expected absolute local lab directory")
    main(options.root.resolve(strict=True), options.site, options.restrictions)
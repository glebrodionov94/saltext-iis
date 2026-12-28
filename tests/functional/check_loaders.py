"""Verify installed wheel against docs/api.md from a private Salt config."""

import inspect
import re
import sys
from pathlib import Path
from importlib.metadata import distribution

import salt.config
import salt.loader


def expected(api):
    groups = [set(), set()]
    for row in api.read_text(encoding="utf8").splitlines():
        if row.startswith("| [`iis_"):
            module, *columns = row.split("|")[1:4]
            for names, column in zip(groups, columns):
                for name in re.findall(r"`(\w+)`", column):
                    names.add(module.split("`")[1] + "." + name)
    if list(map(len, groups)) != [103, 31]:
        raise ValueError("API inventory changed; review expected coverage")
    return groups


def main(config, site, api, mode="full"):
    opts = salt.config.minion_config(str(config.resolve()))
    if opts["file_client"] != "local" or opts["id"] != "iis-wheel-test":
        raise ValueError("Use a private local minion config")
    for item in ("cachedir", "pki_dir", "extension_modules", "sock_dir", "log_file"):
        if not Path(opts[item]).resolve().is_relative_to(config.resolve().parents[1]):
            raise ValueError((item, opts[item]))
    if mode != "baseline":
        dist = distribution("saltext-iis")
        if not any(ep.group == "salt.loader" and ep.value == "saltext.iis" for ep in dist.entry_points):
            raise ValueError("Missing Salt loader entry point")
        import saltext.iis.utils.backend as backend
        if not Path(backend.__file__).resolve().is_relative_to(site.resolve()):
            raise ValueError("Backend outside wheel target")
        if mode == "metadata":
            print("verified entry point, private config and wheel origin")
            return
    opts["grains"] = salt.loader.grains(opts)
    utils = salt.loader.utils(opts)
    execution = salt.loader.minion_mods(opts, utils=utils)
    states = salt.loader.states(opts, execution, utils, salt.loader.serializers(opts))
    for loader, wanted in zip((execution, states), expected(api)):
        actual = {k for k in loader if k.startswith("iis_")}
        if mode == "baseline":
            wanted = set()
        if actual != wanted:
            raise ValueError(("missing", sorted(wanted - actual), "extra", sorted(actual - wanted)))
        for key in sorted(wanted):
            func = inspect.unwrap(loader[key])
            if not Path(inspect.getfile(func)).resolve().is_relative_to(site.resolve()):
                raise ValueError("Wrong origin: " + key)
            if not inspect.getdoc(func):
                raise ValueError("Missing documentation: " + key)
            print(key, inspect.signature(func))
        print("verified", len(actual))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:4]), *sys.argv[4:])
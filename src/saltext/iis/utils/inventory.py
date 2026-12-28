"""Read-only IIS summaries from a single ServerManager."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError
from saltext.iis.utils import a_worker, b_resources, backend, endpoint, isapi_cgi

_FIELDS = {
    "sites": ("name", "site_id", "state", "server_auto_start", "application_pool"),
    "apppools": ("name", "state", "auto_start"),
    "applications": ("site", "name", "application_pool"),
    "virtual_directories": ("site", "application", "name", "physical_path"),
    "bindings": ("site", "protocol", "binding"),
    "workers": ("pid", "apppool"),
    "isapi_cgi": ("path", "allowed"),
}

_IDENTITY = {
    "sites": ("name",),
    "apppools": ("name",),
    "applications": ("site", "name"),
    "virtual_directories": ("site", "application", "name"),
    "bindings": ("site", "protocol", "binding"),
    "isapi_cgi": ("path",),
}

_READ = r"""
# PowerShell silently iterates zero times over $null. Keep empty collections
# distinct from failed property reads and do not unroll singleton collections.
function Require-Collection($values) {
    if ($null -eq $values) { throw 'IIS collection unavailable' }
    return ,$values
}
$result = @{}
foreach ($section in $p.include) {
    $result[$section] = [Collections.Generic.List[object]]::new()
}
$sites = $result.ContainsKey('sites')
$apps = $result.ContainsKey('applications')
$dirs = $result.ContainsKey('virtual_directories')
$bindings = $result.ContainsKey('bindings')
if ($sites -or $apps -or $dirs -or $bindings) {
    foreach ($s in (Require-Collection $sm.Sites)) {
        if ($sites) {
            $site = @{name=$s.Name; site_id=$s.Id; state=$s.State.ToString();
                      server_auto_start=$s.ServerAutoStart; application_pool=$null}
            $result.sites.Add($site)
        }
        if ($sites -or $apps -or $dirs) {
            foreach ($app in (Require-Collection $s.Applications)) {
                if ($sites -and $app.Path -eq '/') {
                    $site.application_pool = $app.ApplicationPoolName
                }
                if ($apps) {
                    $result.applications.Add(@{site=$s.Name; name=$app.Path;
                                              application_pool=$app.ApplicationPoolName})
                }
                if ($dirs) {
                    foreach ($dir in (Require-Collection $app.VirtualDirectories)) {
                        $result.virtual_directories.Add(@{site=$s.Name; application=$app.Path;
                            name=$dir.Path; physical_path=$dir.PhysicalPath})
                    }
                }
            }
        }
        if ($bindings) {
            foreach ($b in (Require-Collection $s.Bindings)) {
                $result.bindings.Add(@{site=$s.Name; protocol=$b.Protocol; binding=$b.BindingInformation})
            }
        }
    }
}
if ($result.ContainsKey('apppools')) {
    foreach ($pool in (Require-Collection $sm.ApplicationPools)) {
        $result.apppools.Add(@{name=$pool.Name; state=$pool.State.ToString(); auto_start=$pool.AutoStart})
    }
}
if ($result.ContainsKey('workers')) {
    foreach ($worker in (Require-Collection $sm.WorkerProcesses)) {
        $result.workers.Add(@{pid=$worker.ProcessId; apppool=$worker.AppPoolName})
    }
}
if ($result.ContainsKey('isapi_cgi')) {
    $section = $sm.GetApplicationHostConfiguration().GetSection('system.webServer/security/isapiCgiRestriction')
    foreach ($item in (Require-Collection $section.GetCollection())) {
        $path = [string]$item['path']
        if ($path -match '^%(SystemRoot|windir|SystemDrive|ProgramFiles|ProgramFiles\(x86\))%(\\[^%]+)\z') {
            $path = [Environment]::GetEnvironmentVariable($Matches[1]) + $Matches[2]
        }
        $result.isapi_cgi.Add(@{path=$path; allowed=$item['allowed']})
    }
}
$result
"""


def collect(include=None):
    """Return a mapping of IIS section names to lists of summary rows.

    Omit ``include`` for all sections or pass a non-empty list of unique names.

    CLI Example:

    .. code-block:: bash

        salt '*' iis_server.inventory include='[sites, applications]'
    """
    if include is not None and (
        not isinstance(include, list) or not include
        or any(not isinstance(key, str) or key not in _FIELDS for key in include)
        or len(set(include)) != len(include)
    ):
        raise SaltInvocationError("include must be a non-empty list of unique IIS inventory sections")
    sections = [key for key in _FIELDS if include is None or key in include]
    result = backend.run(_READ, {"include": sections})
    if not isinstance(result, dict) or set(result) != set(sections):
        raise CommandExecutionError("Unexpected IIS inventory sections")
    return {key: _project(key, result[key]) for key in sections}


def _valid(key, field, value):
    if field in ("server_auto_start", "auto_start", "allowed"):
        return type(value) is bool
    if field == "site_id":
        return type(value) is int and 0 < value <= 0xFFFFFFFF
    if key == "sites" and field == "application_pool" and value is None:
        return True  # A site can be missing its root application.
    return isinstance(value, str) and value.strip() and value.isprintable()


def _project(key, rows):
    if key == "workers":
        return a_worker.project({"items": rows}, None)
    if not isinstance(rows, list):
        raise CommandExecutionError("Unexpected IIS inventory collection")
    items = {}
    for row in rows:
        if not isinstance(row, dict) or not all(
            field in row and _valid(key, field, row[field]) for field in _FIELDS[key]
        ):
            raise CommandExecutionError("Unexpected IIS inventory row")
        item = {field: row[field] for field in _FIELDS[key]}
        if key == "bindings":
            item["protocol"] = endpoint.protocol(item["protocol"])
        try:
            if key == "isapi_cgi":
                isapi_cgi.selector(item["path"])
            elif key == "virtual_directories":
                item["physical_path"] = b_resources.directory(item["physical_path"])
        except SaltInvocationError:
            raise CommandExecutionError("Unsupported IIS inventory path") from None
        identity = tuple(item[field].casefold() for field in _IDENTITY[key])
        public = _summary(key, item)
        if key == "bindings" and "endpoint" in public:
            identity = (identity[0], *endpoint.key(public["endpoint"]))
        if identity in items:
            raise CommandExecutionError("Ambiguous IIS inventory identity")
        items[identity] = public
    return [items[identity] for identity in sorted(items)]

def _summary(key, row):
    """Project validated provider fields into the same keys as scoped reads."""
    if key == "sites":
        return {"site": row["name"], "site_id": row["site_id"], "runtime_state": row["state"],
                "settings": {"server_auto_start": row["server_auto_start"],
                             "root_application": {"application_pool": row["application_pool"]}}}
    if key == "apppools":
        return {"application_pool": row["name"], "runtime_state": row["state"],
                "settings": {"auto_start": row["auto_start"]}}
    if key == "applications":
        return {"site": row["site"], "path": row["name"],
                "settings": {"application_pool": row["application_pool"]}}
    if key == "virtual_directories":
        return {"site": row["site"], "application": row["application"], "path": row["name"],
                "settings": {"physical_path": row["physical_path"]}}
    if key == "isapi_cgi":
        return {"path": row["path"], "settings": {"allowed": row["allowed"]}}
    if row["protocol"] not in endpoint.HTTP:
        if not re.fullmatch(r"[\w.*:+\[\]%-]+", row["binding"]):
            raise CommandExecutionError("Unsupported IIS binding information")
        return {"site": row["site"], "meta": {"supported": False, "protocol": row["protocol"],
                                                "information": row["binding"]}}
    return {"site": row["site"], "endpoint": endpoint.project(row["protocol"], row["binding"])}

"""Translate siteDefaults/logFile values between IIS schema and Salt."""

import re

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import backend, contract, e_collection as collection

_ATTRIBUTES = {
    "log_path": "directory", "log_format": "logFormat", "log_flags": "logExtFileFlags",
    "log_period": "period", "log_truncate_size": "truncateSize",
    "log_local_time_rollover": "localTimeRollover", "log_target_w3c": "logTargetW3C",
    "enabled": "enabled",
}
_FORMATS = ("IIS", "NCSA", "W3C", "Custom")
_PERIODS = ("MaxSize", "Daily", "Weekly", "Monthly", "Hourly")
_TARGETS = ("", "File", "ETW", "File,ETW")
_FLAGS = (
    "Date Time ClientIP UserName SiteName ComputerName ServerIP Method UriStem UriQuery "
    "HttpStatus Win32Status BytesSent BytesRecv TimeTaken ServerPort UserAgent Cookie "
    "Referer ProtocolVersion Host HttpSubStatus"
).split()
_ENUMS = {"log_format": _FORMATS, "log_period": _PERIODS, "log_target_w3c": _TARGETS}

_LOOKUP = """
$sites = $sm.GetApplicationHostConfiguration().GetSection('system.applicationHost/sites')
$log = $sites.GetChildElement('siteDefaults').GetChildElement('logFile')
$row = @{}
foreach ($key in $p.attributes) { $row[$key] = $log[$key] }
$fields = $log.GetChildElement('customFields').GetCollection()
$sources = @('RequestHeader','ResponseHeader','ServerVariable')
$row.customFields = @(foreach ($field in $fields) {
    @{log_field_name=$field['logFieldName']; source_type=$sources[[int]$field['sourceType']];
      source_name=$field['sourceName']}
})
"""
_WRITE = _LOOKUP + """
foreach ($key in $p.attributes) {
    if ($row[$key] -cne $p.before.$key) { throw 'Log defaults changed' }
}
if ($row.customFields.Count -ne $p.original.Count) { throw 'Fields changed' }
for ($i=0; $i -lt $row.customFields.Count; $i++) {
    foreach ($key in $row.customFields[$i].Keys) {
        if ($row.customFields[$i][$key] -cne $p.original[$i].$key) { throw 'Fields changed' }
    }
}
foreach ($property in $p.values.PSObject.Properties) {
    $key = $property.Name
    $value = $property.Value
    if ($key -eq 'truncateSize') { $value = [long]$value }
    if ($key -in @('logFormat','period','logTargetW3C','logExtFileFlags')) { $value = [int]$value }
    $log[$key] = $value
}
foreach ($change in $p.fields) {
    $existing = $null
    foreach ($field in $fields) {
        if ($field['logFieldName'] -ieq $change.log_field_name) { $existing = $field; break }
    }
    if ($change.ensure -eq 'Absent') {
        if ($null -ne $existing) { $fields.Remove($existing) }
        continue
    }
    $new = $null -eq $existing
    if ($new) {
        $existing = $fields.CreateElement('add')
        $existing['logFieldName'] = $change.log_field_name
    }
    $existing['sourceType'] = [array]::IndexOf($sources, $change.source_type)
    $existing['sourceName'] = $change.source_name
    if ($new) { [void]$fields.Add($existing) }
}
$sm.CommitChanges()
$true
"""



_SOURCES = ("RequestHeader", "ResponseHeader", "ServerVariable")


_SENSITIVE = re.compile(
    r"authorization|cookie|password|passwd|token|secret|apikey|allhttp|allraw|"
    r"sessionid|xauth|credential|accesskey|querystring|unencodedurl"
)


def _fields(values):
    if not isinstance(values, (list, tuple)) or not values:
        raise SaltInvocationError("Expected non-empty settings.log_custom_fields")
    seen = set()
    result = []
    for index, value in enumerate(values):
        field = f"settings.log_custom_fields[{index}]"
        if not isinstance(value, dict) or any(v is None for v in value.values()) or (
            value.keys() - {"log_field_name", "source_type", "source_name", "ensure"}
        ):
            raise SaltInvocationError(f"Invalid {field}")
        name = collection.text(value.get("log_field_name"), f"{field}.log_field_name")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name.lower() in seen:
            raise SaltInvocationError(f"Invalid or repeated {field}.log_field_name")
        seen.add(name.lower())
        ensure = value.get("ensure", "Present")
        if ensure == "Absent":
            if value.keys() - {"log_field_name", "ensure"}:
                raise SaltInvocationError(f"Unexpected source for absent {field}")
            result.append(dict(log_field_name=name, ensure=ensure))
            continue
        source = collection.text(value.get("source_name"), f"{field}.source_name")
        if (ensure != "Present" or value.get("source_type") not in _SOURCES
                or not re.fullmatch(r"[A-Za-z0-9_.-]+", source)
                or _SENSITIVE.search(re.sub(r"[_.-]", "", source.lower()))):
            raise SaltInvocationError(f"Invalid or sensitive source in {field}")
        result.append(dict(log_field_name=name, source_type=value["source_type"], source_name=source))
    return result


def _merge(current, fields):
    result = {field["log_field_name"].lower(): field for field in current}
    for field in fields:
        name = field["log_field_name"].lower()
        if field.get("ensure") == "Absent":
            result.pop(name, None)
        else:
            existing = result.get(name, field)
            result[name] = dict(field, log_field_name=existing["log_field_name"])
    return list(result.values())


def settings(values):
    fields = contract.settings(values, _ATTRIBUTES.keys() | {"log_custom_fields"})
    return _validate(**fields)


def _validate(log_path=None, log_format=None, log_flags=None, log_period=None, log_truncate_size=None,
              log_local_time_rollover=None, log_target_w3c=None, enabled=None, log_custom_fields=None):
    result = {}
    if log_path is not None:
        if not re.fullmatch(r'(?i)(?:[a-z]:|%[a-z0-9_]+%)\\[^|"<>?*:]*', collection.text(log_path, "settings.log_path")):
            raise SaltInvocationError("Expected an absolute local directory in settings.log_path")
        result["log_path"] = log_path
    for key, value in (("log_local_time_rollover", log_local_time_rollover), ("enabled", enabled)):
        if value is not None:
            if not isinstance(value, bool):
                raise SaltInvocationError(f"Expected boolean settings.{key}")
            result[key] = value
    if log_truncate_size is not None:
        if type(log_truncate_size) is not int or not 1048576 <= log_truncate_size <= 4294967295:
            raise SaltInvocationError("settings.log_truncate_size must be 1048576..4294967295 bytes")
        if log_period not in (None, "MaxSize"):
            raise SaltInvocationError("Size-based rollover requires settings.log_period=MaxSize")
        log_period = "MaxSize"
        result["log_truncate_size"] = log_truncate_size
    if log_flags is not None:
        if (not isinstance(log_flags, (list, tuple)) or not log_flags
                or any(flag not in _FLAGS for flag in log_flags)
                or len(set(log_flags)) != len(log_flags)):
            raise SaltInvocationError("Expected distinct W3C flags in settings.log_flags")
        result["log_flags"] = [flag for flag in _FLAGS if flag in log_flags]
    if log_custom_fields is not None:
        result["log_custom_fields"] = _fields(log_custom_fields)
    adding_fields = any("source_type" in field for field in result.get("log_custom_fields", ()))
    if log_flags is not None or log_target_w3c is not None or adding_fields:
        if log_format not in (None, "W3C"):
            raise SaltInvocationError("W3C logging options require settings.log_format=W3C")
        log_format = "W3C"
    for key, value in (("log_format", log_format), ("log_period", log_period), ("log_target_w3c", log_target_w3c)):
        if value is not None:
            if not value or value == "Custom" or value not in _ENUMS[key]:
                raise SaltInvocationError(f"Invalid settings.{key}")
            result[key] = value
    return result


def read():
    row = backend.run(_LOOKUP + "$row", {"attributes": list(_ATTRIBUTES.values())})
    try:
        result = {key: row[attr] for key, attr in _ATTRIBUTES.items()}
        for key, options in _ENUMS.items():
            index = result[key]
            if type(index) is not int or index < 0:
                raise ValueError
            result[key] = options[index]
        mask = result["log_flags"]
        if type(mask) is not int or not 0 <= mask < 1 << len(_FLAGS):
            raise ValueError
        result["log_flags"] = [flag for i, flag in enumerate(_FLAGS) if mask & (1 << i)]
        if not (isinstance(result["enabled"], bool) and isinstance(result["log_local_time_rollover"], bool)
                and isinstance(result["log_path"], str) and type(result["log_truncate_size"]) is int):
            raise ValueError
        fields = row["customFields"]
        if not isinstance(fields, list) or any(
            not isinstance(f, dict) or f.keys() != {"source_type", "source_name", "log_field_name"}
            or f.get("source_type") not in _SOURCES
            or not isinstance(f.get("log_field_name"), str) or not isinstance(f.get("source_name"), str)
            for f in fields
        ) or len({f["log_field_name"].lower() for f in fields}) != len(fields):
            raise ValueError
        result["log_custom_fields"] = fields
        return result
    except (TypeError, IndexError, KeyError, ValueError):
        raise CommandExecutionError("Unexpected IIS log defaults") from None


def inventory(row):
    """Project a full reconciliation snapshot without turning dormant values into intent."""
    writable = {}
    inactive = {}
    meta = {"view": "effective", "inactive": inactive}
    for key, value in row.items():
        if ((key == "log_truncate_size" and row["log_period"] != "MaxSize")
                or (key in ("log_flags", "log_target_w3c", "log_custom_fields")
                    and (row["log_format"] != "W3C" or not value))):
            inactive[key] = value
            continue
        # Native IIS can contain values outside our write policy (e.g. UNC paths
        # or sensitive sources). Never replay them or infer a replacement format.
        try:
            _validate(**{key: value})
        except SaltInvocationError:
            meta.setdefault("read_only", {})[key] = value
        else:
            writable[key] = value
    return {"settings": writable, "meta": meta}


def _encode(values):
    result = {}
    for key, value in values.items():
        if key == "log_custom_fields":
            continue
        if key in _ENUMS:
            value = _ENUMS[key].index(value)
        elif key == "log_flags":
            value = sum(1 << _FLAGS.index(flag) for flag in value)
        result[_ATTRIBUTES[key]] = value
    return result


def plan(row, desired):
    if "log_custom_fields" in desired:
        desired = dict(desired, log_custom_fields=_merge(row["log_custom_fields"], desired["log_custom_fields"]))
    return collection.diff(row, desired, ("log_path",))


def apply(desired, test):
    def write(before, changes):
        values = {key: desired[key] for key in changes}
        return backend.run(_WRITE, dict(attributes=list(_ATTRIBUTES.values()),
                                        before=_encode(before), values=_encode(values),
                                        original=before["log_custom_fields"],
                                        fields=values.get("log_custom_fields", [])))

    return collection.reconcile(test, read, lambda row: plan(row, desired), write, identity={})

"""Explicit IIS application handler locations and local web.config ownership."""

import ctypes
import hashlib
import os
import re
from contextlib import ExitStack, contextmanager
from pathlib import PureWindowsPath
from xml.dom import minidom

from salt.exceptions import CommandExecutionError, SaltInvocationError

from saltext.iis.utils import b_resources, backend, contract


def scope(value, clear_inherited=None):
    canonical = contract.scope(value, application=True, web_config=True)
    site = canonical.get("site")
    application = canonical.get("application")
    configuration_scope = canonical["configuration_scope"]
    if clear_inherited is not None and type(clear_inherited) is not bool:
        raise SaltInvocationError("Expected boolean clear_inherited")
    if application is None:
        if configuration_scope != "apphost" or clear_inherited is not None:
            raise SaltInvocationError("Explicit site and application required")
        return canonical
    if site is None or b_resources.virtual_path(application, root=True) != application:
        raise SaltInvocationError("Expected a site and absolute IIS application path")
    return canonical


_APPLICATION = """
if ($sm.GetRedirectionConfiguration().GetSection('configurationRedirection')['enabled']) {
    throw 'Shared configuration is not supported'
}
$site = $sm.Sites[[string]$p.site]
if ($null -eq $site -or ![string]::Equals($site.Name, $p.site, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Site not found'
}
$app = $site.Applications[[string]$p.application]
if ($null -eq $app -or ![string]::Equals($app.Path, $p.application, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Application not found'
}
$location = $site.Name
if ($app.Path -ne '/') { $location += $app.Path }
$config = $sm.GetApplicationHostConfiguration()
$section = $config.GetSection($p.section, $location)
$items = $section.GetCollection()
if ($section.Schema.CollectionSchema.IsMergeAppend -ne $false) { throw 'Unexpected handler order' }
"""

# IsLocallyStored does not identify a location within the same file. Resolve
# membership and clear explicitly, including when the parent collection is empty.
APPHOST = _APPLICATION + r"""
$xml = [Xml.XmlDocument]::new()
$xml.XmlResolver = $null
$options = [Xml.XmlReaderSettings]::new()
$options.DtdProcessing = [Xml.DtdProcessing]::Prohibit
$reader = [Xml.XmlReader]::Create("$env:SystemRoot\System32\inetsrv\config\applicationHost.config", $options)
try { $xml.Load($reader) } finally { $reader.Dispose() }
$local = $null
foreach ($node in $xml.SelectNodes('/configuration/location')) {
    if (![string]::Equals($node.GetAttribute('path').TrimEnd('/'), $location, [StringComparison]::OrdinalIgnoreCase)) { continue }
    foreach ($handlers in $node.SelectNodes('system.webServer/handlers')) {
        if ($null -ne $local -or $handlers.HasAttribute('configSource')) { throw 'Ambiguous location' }
        $local = $handlers
    }
}
$localNodes = [Collections.Generic.Dictionary[string,Xml.XmlElement]]::new([StringComparer]::Ordinal)
$neighbors = @()
$cleared = $false
if ($null -ne $local) {
    $cleared = $null -ne $local.SelectSingleNode('clear')
    if (!$cleared -and $p.clear_inherited -and $null -ne $local.SelectSingleNode('remove')) {
        throw 'Cannot preserve removal directives'
    }
    foreach ($add in $local.SelectNodes('add')) {
        $name = $add.GetAttribute('name')
        $localNodes.Add($name, $add)
        if (![string]::Equals($name, $p.name, [StringComparison]::Ordinal)) { $neighbors += $name }
    }
    # The effective collection hides inherited handlers suppressed by a local remove.
    if ($p.ensure_present -and !$localNodes.ContainsKey($p.name)) {
        foreach ($directive in $local.SelectNodes('remove')) {
            if ([string]::Equals($directive.GetAttribute('name'), $p.name, [StringComparison]::Ordinal)) {
                throw 'Refusing to shadow a local handler removal'
            }
        }
    }
}
$parentNames = [Collections.Generic.HashSet[string]]::new([StringComparer]::Ordinal)
$keep = @()
foreach ($item in $items) {
    if ($localNodes.ContainsKey($item['name'])) { $keep += $item }
    else { [void]$parentNames.Add($item['name']) }
}
if (($cleared -and $parentNames.Count) -or $keep.Count -ne $localNodes.Count) { throw 'Unresolved local handlers' }
"""

CLEAR = """
if (![Linq.Enumerable]::SequenceEqual([string[]]$neighbors, [string[]]$p.neighbors)) {
    throw 'Local handler set changed'
}
if ($p.cleared -ne $cleared) { throw 'Handler inheritance changed' }
if ($p.clear_inherited -and !$cleared) {
    # Detached MWA elements cannot be re-added: Add can silently lose them.
    # Copy only explicitly stored attributes using their native schema types.
    $copies = @()
    foreach ($item in $keep) {
        $copy = $items.CreateElement('add')
        foreach ($attr in $localNodes[$item['name']].Attributes) {
            $copy[$attr.Name] = $item[$attr.Name]
        }
        if ([string]::Equals($copy['name'], $p.name, [StringComparison]::Ordinal)) { $entry = $copy }
        $copies += $copy
    }
    $items.Clear()
    $parentNames.Clear()
    foreach ($copy in $copies) { [void]$items.Add($copy) }
    if ($items.Count -ne $keep.Count) { throw 'Handler preservation failed' }
}
"""


# Resolve the application from AppHost only. GetWebConfiguration can cause IIS
# to open parent directories and configSource files outside the selected root.
_WEB = _APPLICATION + """
$dir = $app.VirtualDirectories['/']
if ($null -eq $dir -or $section.OverrideModeEffective.ToString() -ne 'Allow') {
    throw 'Missing root or handlers not delegated'
}
$default = $items.CreateElement('add')
$defaults = @{}
foreach ($field in $p.attributes.PSObject.Properties) {
    $v = $default[$field.Value]
    if ($field.Name -in @('resource_type','require_access')) { $v = $p.enums.($field.Name)[[int]$v] }
    $defaults[$field.Name] = $v
}
$collision = $false
foreach ($item in $items) {
    if ([string]::Equals($item['name'], $p.name, [StringComparison]::Ordinal)) { $collision = $true }
}
@{root=[Environment]::ExpandEnvironmentVariables($dir.PhysicalPath); defaults=$defaults; collision=$collision}
"""
_LIMIT = 4 * 1024 * 1024


def _require(condition):
    if not condition:
        raise ValueError("Unsupported application configuration")


def _path(root):
    # Reject device names, ADS, mapped shares and SUBST aliases *before* opening.
    root = root.replace("/", "\\").removesuffix("\\")
    _require(re.fullmatch(r"[A-Za-z]:\\[^:*?\"<>|%]+", root) and root.isprintable())
    for part in root[3:].split("\\"):
        reserved = os.path.isreserved(part) if hasattr(os.path, "isreserved") else PureWindowsPath(part).is_reserved()
        _require(part and not part.endswith((".", " ")) and not reserved)
    device = ctypes.create_unicode_buffer(1024)
    _require(ctypes.windll.kernel32.QueryDosDeviceW(root[:2], device, len(device))
             and re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", device.value))
    return PureWindowsPath(root) / "web.config"


@contextmanager
def _pinned(path, directory=False, write=False, create=False):
    # Open one component at a time, never sharing delete access or following
    # reparse points. Inspect the opened object, not a subsequent path lookup.
    import _winapi
    import msvcrt

    access = 0x81 if directory else _winapi.GENERIC_READ  # READ_ATTRIBUTES | LIST_DIRECTORY
    if write:
        access |= _winapi.GENERIC_WRITE
    if create:
        access |= 0x00010000  # DELETE, only for our CREATE_NEW handle
    flags = 0x00200000 | (0x02000000 if directory else 0)  # OPEN_REPARSE_POINT, BACKUP_SEMANTICS
    handle = _winapi.CreateFile(str(path), access, 1, 0, 1 if create else _winapi.OPEN_EXISTING, flags, 0)
    fd = None
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDWR if write else os.O_RDONLY))
        stat = os.fstat(fd)
        _require(not stat.st_file_attributes & 0x400 and bool(stat.st_file_attributes & 0x10) == directory)
        if not directory:
            _require(stat.st_nlink == 1 and stat.st_size <= _LIMIT)
        yield fd
    except BaseException:
        if create:
            # FileDispositionInfo: delete on close using the original handle.
            # Never reopen by name, even if marking the file for deletion fails.
            delete = ctypes.c_ubyte(1)
            _require(ctypes.windll.kernel32.SetFileInformationByHandle(
                ctypes.c_void_p(handle), 4, ctypes.byref(delete), ctypes.sizeof(delete)
            ))
        raise
    finally:
        if fd is None:
            _winapi.CloseHandle(handle)
        else:
            os.close(fd)


@contextmanager
def _file(path, writing):
    with ExitStack() as stack:
        for parent in reversed(path.parents):
            stack.enter_context(_pinned(parent, directory=True))
        try:
            fd = stack.enter_context(_pinned(path, write=writing))
        except FileNotFoundError:
            fd = None
        data = None if fd is None else os.read(fd, _LIMIT + 1)
        if data is not None:
            _require(len(data) == os.fstat(fd).st_size)
        yield data, fd


def _elements(node):
    return [child for child in node.childNodes if child.nodeType == child.ELEMENT_NODE]


def _child(node, tag):
    matches = [child for child in _elements(node) if child.tagName == tag]
    _require(len(matches) <= 1)
    return matches[0] if matches else node.appendChild(node.ownerDocument.createElement(tag))


def _local_row(entry, payload, defaults):
    row = dict(defaults, _inherited=False)
    for key, attr in payload["attributes"].items():
        if entry.hasAttribute(attr):
            value = entry.getAttribute(attr)
            if key == "allow_path_info":
                value = {"true": True, "false": False}[value.lower()]
            elif key == "response_buffer_limit":
                _require(re.fullmatch("[0-9]+", value))
                value = int(value)
            row[key] = value
    _require(row["path"] and row["verb"])
    return row


def _parse(data, payload, defaults, rows=None):
    text = "<configuration/>" if data is None else data.decode("utf-8-sig")
    _require("<!DOCTYPE" not in text and "\0" not in text)
    doc = minidom.parseString(text)
    root = doc.documentElement
    _require(root.tagName == "configuration" and not root.namespaceURI
             and (doc.encoding or "utf-8").lower() == "utf-8")
    for location in root.getElementsByTagName("location"):
        _require(not location.getElementsByTagName("handlers"))
    server = _child(root, "system.webServer")
    handlers = _child(server, "handlers")
    _require(not server.namespaceURI and not handlers.namespaceURI
             and not handlers.hasAttribute("configSource"))
    children = _elements(handlers)
    cleared = False
    entry = anchor = row = None
    local = {}
    removals = {}
    for index, node in enumerate(children):
        _require(not node.namespaceURI and not _elements(node))
        if node.tagName == "clear":
            _require(index == 0 and not node.hasAttributes())
            cleared = True
            continue
        name = node.getAttribute("name")
        _require(name and node.tagName in ("add", "remove"))
        if node.tagName == "remove":
            # A remove may precede a replacement add, never follow it.
            _require(name not in local and name not in removals)
            removals[name] = node
            continue
        _require(name not in local)
        local[name] = node
        if name == "StaticFile":
            anchor = node
        if rows is not None:
            rows.append(_local_row(node, payload, defaults))
            continue
        if name != payload["name"]:
            continue
        entry = node
        row = _local_row(entry, payload, defaults)
    neighbors = [name for name in local if name != payload["name"]]
    return handlers, entry, anchor, row, cleared, neighbors, list(removals)


def web_inventory(payload):
    """Read only local additions from one pinned application file."""
    info = backend.run(_WEB, payload)
    rows = []
    try:
        with _file(_path(info["root"]), False) as (data, _):
            _parse(data, payload, info["defaults"], rows)
    except Exception:
        raise CommandExecutionError("Cannot safely read IIS application web.config") from None
    return {"rows": rows}


def _save(fd, data):
    os.lseek(fd, 0, os.SEEK_SET)
    _require(os.write(fd, data) == len(data))
    os.ftruncate(fd, len(data))
    os.fsync(fd)


def web_config(payload, before=None, values=None):
    """Read or conditionally update one local handler, never returning file contents."""
    info = backend.run(_WEB, payload)
    try:
        path = _path(info["root"])
        with _file(path, before is not None) as (data, fd):
            handlers, entry, anchor, row, cleared, neighbors, removals = _parse(data, payload, info["defaults"])
            if payload.get("ensure_present"):
                _require(not payload["clear_inherited"] or cleared or not removals)
                if payload["name"] in removals:
                    # Only an existing local replacement is ours to update.
                    _require(entry is not None)
                else:
                    _require(not info["collision"] or cleared or payload["clear_inherited"])
            snapshot = dict(row=row, cleared=cleared, neighbors=neighbors, removals=removals, root=path,
                            revision=None if data is None else hashlib.sha256(data).digest())
            if before is None:
                return snapshot
            _require(before == snapshot)
            doc = handlers.ownerDocument
            if payload["clear_inherited"] and not cleared:
                handlers.insertBefore(doc.createElement("clear"), handlers.firstChild)
            if values is None:
                handlers.removeChild(entry)
            else:
                if entry is None:
                    entry = handlers.insertBefore(doc.createElement("add"), anchor)
                for key, value in values.items():
                    text = str(value).lower() if isinstance(value, bool) else str(value)
                    entry.setAttribute(payload["attributes"][key], text)
            output = doc.toxml(encoding="utf-8")
            _require(len(output) <= _LIMIT)
            _parse(output, payload, info["defaults"])
            if fd is None:
                with _pinned(path, write=True, create=True) as new:
                    _save(new, output)
            else:
                # Preserve the ACL and never reopen by name. Restore original
                # bytes on a failed write; external editors must be quiescent.
                try:
                    _save(fd, output)
                except Exception:
                    _save(fd, data)
                    raise
            return True
    except Exception:
        raise CommandExecutionError("Cannot safely manage IIS application web.config") from None

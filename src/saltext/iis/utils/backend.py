"""Private Salt adapter and Windows IIS transport."""

import base64
import json
import subprocess
import contextlib
import copy
import ctypes
import os
from pathlib import Path

from salt.exceptions import CommandExecutionError, SaltInvocationError


def check_test(test):
    if type(test) is not bool:
        raise SaltInvocationError("test must be a boolean")


def outcome(changes, test):
    """Return the public execution result for a verified change or plan."""
    check_test(test)
    if not isinstance(changes, dict):
        raise CommandExecutionError("Invalid IIS changes")
    comment = ("IIS configuration is already in the requested state." if not changes else
               "IIS changes are planned." if test else "IIS changes applied.")
    return {"result": None if test and changes else True, "changes": changes, "comment": comment}


class RuntimeFailure(CommandExecutionError):
    """An independently verified write preceded a failed runtime action."""

    def __init__(self, changes):
        super().__init__("IIS configuration verified; runtime action failed. Check current state.")
        self.info = {"changes": changes}


def state(name, opts, execute, /, **kwargs):
    """Isolate input and never echo exception data from IIS or invocation arguments."""
    ret = {"name": name, "result": False, "changes": {}, "comment": "IIS operation failed; verify current configuration before retrying."}
    try:
        preview = opts.get("test", False)
        check_test(preview)
        data = execute(test=preview, **copy.deepcopy(kwargs))
        if not isinstance(data, dict) or set(data) != {"changes", "result", "comment"} or not isinstance(data["changes"], dict):
            return ret
        verified = outcome(data["changes"], preview)
        if data["result"] is not verified["result"] or not isinstance(data["comment"], str):
            return ret
    except RuntimeFailure as exc:
        if not preview:
            ret.update(changes=exc.info["changes"], comment="IIS configured but runtime reconciliation failed.")
        return ret
    except SaltInvocationError:
        ret["comment"] = "Invalid IIS arguments; check the resource documentation."
        return ret
    except Exception:
        return ret
    ret.update(verified)
    return ret


_SYSTEM = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
_PS = _SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def virtual(name):
    if os.name != "nt" or not _PS.is_file() or not (_SYSTEM / "inetsrv" / "Microsoft.Web.Administration.dll").is_file():
        return False, "Windows PowerShell and the IIS management API are required"
    return name


def state_virtual(name, functions, required):
    key = f"{name}.{required}"
    return name if key in functions else (False, f"Missing execution function {key}")


@contextlib.contextmanager
def locked():
    """Serialize local saltext-iis writers; external IIS editors do not participate."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    create.restype = ctypes.c_void_p
    kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel.CloseHandle.argtypes = kernel.ReleaseMutex.argtypes = [ctypes.c_void_p]
    handle = create(None, False, r"Global\saltext-iis-config-v1")
    if not handle:
        raise CommandExecutionError("Cannot open IIS writer lock")
    try:
        status = kernel.WaitForSingleObject(handle, 60000)
        if status not in (0, 128):
            raise CommandExecutionError("Cannot acquire IIS writer lock")
        try:
            if status == 128:
                raise CommandExecutionError("Previous writer terminated; inspect IIS before retrying")
            yield
        finally:
            kernel.ReleaseMutex(handle)
    finally:
        kernel.CloseHandle(handle)


_PREFIX = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = $WarningPreference = 'SilentlyContinue'
[Console]::OutputEncoding = New-Object Text.UTF8Encoding($false)
try {
    $p = ConvertFrom-Json -InputObject ([Console]::In.ReadToEnd())
    Add-Type -Path "$env:SystemRoot\System32\inetsrv\Microsoft.Web.Administration.dll"
    $sm = New-Object Microsoft.Web.Administration.ServerManager
    try {
        $answer = & {
"""
_SUFFIX = r"""
        }
        if ($null -eq $answer) { $answer = $null }
        if ($answer -is [array]) { $answer = @($answer | ForEach-Object { ,$_ }) }
        [Console]::Write((ConvertTo-Json -InputObject @{value=$answer} -Compress -Depth 40))
    } finally { $sm.Dispose() }
} catch { exit 1 }
"""


def run(script, payload):
    """Execute trusted module source only. All arguments go through stdin, never argv."""
    encoded = base64.b64encode((_PREFIX + script + _SUFFIX).encode("utf-16le")).decode("ascii")
    try:
        data = json.dumps(payload, ensure_ascii=True, allow_nan=False).encode("ascii")
    except (ValueError, TypeError):
        raise SaltInvocationError("Invalid IIS request data") from None
    try:
        proc = subprocess.run(
            [str(_PS), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90, check=True,
            cwd=str(_SYSTEM),
        )
        return json.loads(proc.stdout.decode("utf-8-sig"))["value"]
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        raise CommandExecutionError("IIS request failed; verify permissions, configuration and current state") from None
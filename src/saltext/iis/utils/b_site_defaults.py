"""Server-level defaults under system.applicationHost/sites."""

from salt.exceptions import SaltInvocationError
from saltext.iis.utils import b_resources as resources


def _log_format(value):
    if value not in ("W3C", "IIS", "NCSA", "Custom"):
        raise SaltInvocationError("log_format must be W3C, IIS, NCSA or Custom")
    return value


FIELDS = {
    "log_format": _log_format,
    "log_directory": resources.directory,
    "trace_log_directory": resources.directory,
    "default_application_pool": resources.identifier,
    "allow_sub_dir_config": resources.boolean,
}

READ = """
@{
    log_format = $sm.SiteDefaults.LogFile.LogFormat.ToString()
    log_directory = $sm.SiteDefaults.LogFile.Directory
    trace_log_directory = $sm.SiteDefaults.TraceFailedRequestsLogging.Directory
    default_application_pool = $sm.ApplicationDefaults.ApplicationPoolName
    allow_sub_dir_config = $sm.VirtualDirectoryDefaults['allowSubDirConfig']
}
"""

WRITE = """
$v = $p.values
$keys = @($v.PSObject.Properties.Name)
if ($keys -contains 'log_format') {
    $sm.SiteDefaults.LogFile.LogFormat = [Microsoft.Web.Administration.LogFormat]$v.log_format
}
if ($keys -contains 'log_directory') { $sm.SiteDefaults.LogFile.Directory = $v.log_directory }
if ($keys -contains 'trace_log_directory') {
    $sm.SiteDefaults.TraceFailedRequestsLogging.Directory = $v.trace_log_directory
}
if ($keys -contains 'default_application_pool') {
    if ($null -eq $sm.ApplicationPools[$v.default_application_pool]) { throw 'Missing pool' }
    $sm.ApplicationDefaults.ApplicationPoolName = $v.default_application_pool
}
if ($keys -contains 'allow_sub_dir_config') {
    $sm.VirtualDirectoryDefaults['allowSubDirConfig'] = $v.allow_sub_dir_config
}
$sm.CommitChanges()
$true
"""

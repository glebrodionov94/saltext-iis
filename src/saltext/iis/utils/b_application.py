"""Non-root application identity and ServerManager operations."""

from saltext.iis.utils import b_resources as resources

FIELDS = resources.APP_FIELDS


def identity(name, site):
    return {"site": resources.identifier(site), "name": resources.virtual_path(name)}


_PROJECT = """
function Read-Application($app) {
    $settings = $app
    @{
        site = $s.Name
        name = $app.Path
""" + resources.APP_READ + """
    }
}
$s = $sm.Sites[$p.site]
"""
READ = _PROJECT + """
if ($null -ne $s -and $null -ne $s.Applications[$p.name]) {
    Read-Application $s.Applications[$p.name]
} else { $null }
"""
LIST = _PROJECT + """
@{items=@(if ($null -ne $s) {
    foreach ($app in $s.Applications) {
        if ($app.Path -ne '/') { Read-Application $app }
    }
})}
"""

_PARENT = """
$s = $sm.Sites[$p.site]
if ($null -eq $s) { throw 'Site not found' }
$app = $s.Applications[$p.name]
"""
WRITE = _PARENT + """
$v = $p.values
$keys = @($v.PSObject.Properties.Name)
if ($p.create) {
    if ($null -ne $app) { throw 'Application already exists' }
    $app = $s.Applications.Add($p.name, $v.physical_path)
} elseif ($null -eq $app) { throw 'Application not found' }
$settings = $app
""" + resources.APP_WRITE + """
$sm.CommitChanges()
$true
"""
REMOVE = _PARENT + """
if ($null -eq $app -or $app.Path -eq '/') { throw 'Invalid application' }
$s.Applications.Remove($app)
$sm.CommitChanges()
$true
"""

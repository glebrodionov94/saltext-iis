"""Virtual directory operations scoped to exactly one site and application."""

from saltext.iis.utils import b_resources as resources

FIELDS = {
    "physical_path": resources.directory,
    "allow_sub_dir_config": resources.boolean,
}


def parent(site, application):
    return {
        "site": resources.identifier(site),
        "application": resources.virtual_path(application, root=True),
    }


def identity(name, site, application):
    return dict(parent(site, application), name=resources.virtual_path(name))


_SCOPE = """
$s = $sm.Sites[$p.site]
$app = $null
if ($null -ne $s) { $app = $s.Applications[$p.application] }
"""
_PROJECT = _SCOPE + """
function Read-Directory($directory) {
    @{
        site = $s.Name
        application = $app.Path
        name = $directory.Path
        physical_path = $directory.PhysicalPath
        allow_sub_dir_config = $directory['allowSubDirConfig']
    }
}
"""
READ = _PROJECT + """
if ($null -ne $app -and $null -ne $app.VirtualDirectories[$p.name]) {
    Read-Directory $app.VirtualDirectories[$p.name]
} else { $null }
"""
LIST = _PROJECT + """
@{items=@(if ($null -ne $app) {
    foreach ($directory in $app.VirtualDirectories) {
        if ($directory.Path -ne '/') { Read-Directory $directory }
    }
})}
"""
_PARENT = _SCOPE + """
if ($null -eq $app) { throw 'Application not found' }
$directory = $app.VirtualDirectories[$p.name]
"""
WRITE = _PARENT + """
$v = $p.values
$keys = @($v.PSObject.Properties.Name)
if ($p.create) {
    if ($null -ne $directory) { throw 'Virtual directory already exists' }
    $directory = $app.VirtualDirectories.Add($p.name, $v.physical_path)
} elseif ($null -eq $directory) { throw 'Virtual directory not found' }
if ($keys -contains 'physical_path') { $directory.PhysicalPath = $v.physical_path }
if ($keys -contains 'allow_sub_dir_config') { $directory['allowSubDirConfig'] = $v.allow_sub_dir_config }
$sm.CommitChanges()
$true
"""
REMOVE = _PARENT + """
if ($null -eq $directory -or $directory.Path -eq '/') { throw 'Invalid virtual directory' }
$app.VirtualDirectories.Remove($directory)
$sm.CommitChanges()
$true
"""

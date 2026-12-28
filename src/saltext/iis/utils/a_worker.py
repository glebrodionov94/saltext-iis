"""Minimal projection of IIS worker process identities."""

from salt.exceptions import CommandExecutionError

READ = r"""
@{items=@(foreach ($worker in $sm.WorkerProcesses) {
    if ($null -eq $p.apppool -or $worker.AppPoolName -eq $p.apppool) {
        @{pid=$worker.ProcessId; apppool=$worker.AppPoolName}
    }
})}
"""


def project(result, apppool):
    """Reject malformed or out-of-scope inventory instead of reporting idle pools."""
    if not isinstance(result, dict) or not isinstance(result.get("items"), list):
        raise CommandExecutionError("Unexpected IIS worker inventory")
    rows = []
    seen = set()
    for row in result["items"]:
        if (not isinstance(row, dict) or type(row.get("pid")) is not int
                or not 0 < row["pid"] <= 0xFFFFFFFF or row["pid"] in seen
                or not isinstance(row.get("apppool"), str) or not row["apppool"].strip()
                or (apppool is not None and row["apppool"].casefold() != apppool.casefold())):
            raise CommandExecutionError("Unexpected IIS worker identity")
        seen.add(row["pid"])
        rows.append({"pid": row["pid"], "application_pool": row["apppool"]})
    return sorted(rows, key=lambda row: row["pid"])

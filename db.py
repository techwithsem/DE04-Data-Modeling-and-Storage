"""
db.py: one small helper used by the other scripts.
it runs psql inside the postgres container, so nothing needs to be installed
on your own computer except docker and python. works on windows, mac and linux.
"""
import subprocess

CONTAINER = "healthtech-pg"


def run_psql(db, *args, workdir=None, check=True, capture=False):
    """run psql against a database inside the container.

    db       the database name, for example "healthtech_x4"
    args     extra psql arguments, for example "-f", "/work/sql/reporting/03_refresh.sql"
    workdir  folder inside the container to run from (psql's \\copy reads files from here)
    """
    cmd = ["docker", "exec", "-i"]
    if workdir:
        cmd += ["-w", workdir]
    # the user name comes from the container's own environment (set from .env),
    # so the password never has to be typed or stored in these scripts
    cmd += [CONTAINER, "sh", "-c",
            'psql -X -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 "$@"', "psql", "-d", db, *args]
    result = subprocess.run(cmd, text=True, capture_output=capture)
    if check and result.returncode != 0:
        raise SystemExit(f"psql failed on database {db} (exit code {result.returncode})")
    return result

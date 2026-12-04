"""
db.py: one small helper used by the other scripts.
it runs psql inside the postgres container, so nothing needs to be installed
on your own computer except docker and python. works on windows, mac and linux.
"""
import subprocess

# this is the name of the postgres container started by docker compose.
CONTAINER = "healthtech-pg"


def run_psql(db, *args, workdir=None, check=True, capture=False):
    """runs psql against a database inside the container and stops the script if psql fails.

    db       the database name, for example "healthtech_x4"
    args     extra psql arguments, for example "-f", "/work/sql/reporting/03_refresh.sql"
    workdir  folder inside the container to run from (psql's \\copy reads files from here)
    """
    # this builds the docker command, adding the working folder when one is given.
    cmd = ["docker", "exec", "-i"]
    if workdir:
        cmd += ["-w", workdir]
    # the user name comes from the container's own settings (taken from .env), so no password is stored in these scripts.
    cmd += [CONTAINER, "sh", "-c",
            'psql -X -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 "$@"', "psql", "-d", db, *args]
    # this runs psql and stops the script with a clear message if it failed.
    result = subprocess.run(cmd, text=True, capture_output=capture)
    if check and result.returncode != 0:
        raise SystemExit(f"psql failed on database {db} (exit code {result.returncode})")
    return result

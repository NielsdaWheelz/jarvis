"""Provision the first database and authenticate its public logins."""

import hashlib
import re
import secrets
import stat
import subprocess
import sys
from pathlib import Path

import psycopg
from memory_credentials import ETC, memory_identity, publish

MIGRATOR = "jarvis_migrator"
RUNTIME = "jarvis_runtime"
MEMORY = "jarvis_memory"
FILES = {
    MIGRATOR: ("migration.env", "JARVIS_MIGRATION_DATABASE_URL"),
    RUNTIME: ("database-runtime.env", "JARVIS_DATABASE_URL"),
    MEMORY: ("database-memory.env", "JARVIS_DATABASE_URL"),
}
OCCUPIED = (
    Path(__file__).resolve().parents[1] / "migrations" / "database_occupied.sql"
).read_text()
# Suppress standard PostgreSQL statement logging before creating login passwords.
QUIET = """BEGIN; SET LOCAL log_statement=none; SET LOCAL log_duration=off;
SET LOCAL log_min_duration_statement=-1; SET LOCAL log_min_error_statement=panic;"""


def postgres(database, statement):
    return subprocess.run(
        [
            "sudo",
            "-n",
            "-u",
            "postgres",
            "psql",
            "-XqAtw",
            "-v",
            "ON_ERROR_STOP=1",
            "-h",
            "/var/run/postgresql",
            "-p",
            "5432",
            "-d",
            database,
        ],
        input=statement,
        text=True,
        capture_output=True,
        check=True,
    ).stdout.strip()


def credential(role, *, create=False):
    filename, variable = FILES[role]
    path = ETC / filename
    prefix = f"{variable}=postgresql+psycopg://{role}:"
    suffix = "@127.0.0.1:5432/jarvis\n"
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            return None
        ETC.mkdir(mode=0o700, exist_ok=True)
        password = secrets.token_hex(32)
        publish(path, (prefix + password + suffix).encode())
        return password
    if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077:
        raise RuntimeError(f"invalid private credential file {filename}")
    match = re.fullmatch(
        re.escape(prefix) + r"([0-9a-f]{64})" + re.escape(suffix), path.read_text()
    )
    if not match:
        raise RuntimeError(f"invalid credential for {role}")
    return match[1]


def authenticate(database, role, password):
    with psycopg.connect(
        host="127.0.0.1",
        port=5432,
        dbname=database,
        user=role,
        password=password,
        require_auth="password,md5,scram-sha-256",
    ):
        pass


def bootstrap():
    if ETC.exists() or ETC.is_symlink():
        info = ETC.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid or info.st_mode & 0o067:
            raise RuntimeError("private configuration directory has unexpected access")
    roles = set(
        postgres(
            "postgres",
            """
        SELECT CASE WHEN rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole
                   OR rolreplication OR rolbypassrls)
                   AND NOT EXISTS (SELECT FROM pg_auth_members
                                   WHERE member=r.oid OR roleid=r.oid)
                   AND (rolname <> 'jarvis_memory' OR NOT EXISTS (
                       SELECT FROM pg_shdepend WHERE refclassid='pg_authid'::regclass
                       AND refobjid=r.oid AND deptype='o'))
               THEN rolname ELSE 'unexpected' END
        FROM pg_roles r
        WHERE rolname IN ('jarvis_runtime','jarvis_migrator','jarvis_memory')
    """,
        ).splitlines()
    )
    pair = {MIGRATOR, RUNTIME}
    if roles not in (set(), pair, pair | {MEMORY}):
        raise RuntimeError("unexpected existing database logins")
    owner = postgres(
        "postgres",
        "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='jarvis'",
    )
    passwords = {role: credential(role) for role in FILES}
    if (owner or roles) and (
        not pair <= roles or any(passwords[r] is None for r in roles)
    ):
        raise RuntimeError("existing database or login lacks its private credentials")
    for role in (MIGRATOR, RUNTIME):
        if passwords[role] is None:
            passwords[role] = credential(role, create=True)
    # The staging name is an identifier, never a login credential. CREATE DATABASE
    # cannot share a transaction with its ownership, extension and grant changes.
    identity = hashlib.sha256(
        (passwords[MIGRATOR] + passwords[RUNTIME]).encode()
    ).hexdigest()
    stage = "jarvis_bootstrap_" + identity[:32]
    stage_owner = postgres(
        "postgres",
        f"SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname='{stage}'",
    )
    if not owner and MEMORY in roles:
        raise RuntimeError("existing memory login has no final database")
    if owner and stage_owner:
        raise RuntimeError("both staging and final database names are occupied")
    if owner:
        if owner != MIGRATOR:
            raise RuntimeError("existing database has another owner")
        database = "jarvis"
    else:
        database = stage
        if not stage_owner:
            if roles:
                raise RuntimeError("existing logins have no matching staging database")
            postgres("postgres", f"CREATE DATABASE {stage}")
            stage_owner = "postgres"
        if stage_owner != (MIGRATOR if roles else "postgres"):
            raise RuntimeError("staging database has another owner")

    if postgres(database, OCCUPIED) != "f":
        raise RuntimeError(
            "existing deployment requires the verified stopped source/target cut"
        )
    if not roles:
        postgres(
            database,
            f"""{QUIET}
            CREATE ROLE {MIGRATOR} LOGIN PASSWORD '{passwords[MIGRATOR]}';
            CREATE ROLE {RUNTIME} LOGIN PASSWORD '{passwords[RUNTIME]}';
            ALTER DATABASE {database} OWNER TO {MIGRATOR};
            REVOKE ALL ON DATABASE {database} FROM PUBLIC;
            GRANT CONNECT ON DATABASE {database} TO {MIGRATOR}, {RUNTIME};
            CREATE EXTENSION vector VERSION '0.8.6' SCHEMA public;
            COMMIT;
        """,
        )
    ready = postgres(
        database,
        """
        SELECT current_setting('TimeZone') = 'UTC' AND EXISTS (
            SELECT FROM pg_database WHERE datname=current_database()
            AND pg_encoding_to_char(encoding)='UTF8' AND datlocprovider='c')
          AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN
            ('jarvis_memory','jarvis_runtime') AND has_schema_privilege(oid,
            'public','CREATE'))
          AND EXISTS (
            SELECT FROM pg_extension WHERE extname='vector' AND extversion='0.8.6'
                AND extnamespace='public'::regnamespace)
          AND NOT EXISTS (
            SELECT FROM pg_database d,
                aclexplode(COALESCE(d.datacl,acldefault('d',d.datdba))) a
            WHERE datname=current_database() AND grantee <> datdba AND
                (grantee NOT IN (SELECT oid FROM pg_roles
                                 WHERE rolname IN ('jarvis_runtime','jarvis_memory'))
                OR privilege_type <> 'CONNECT' OR is_grantable))
          AND has_database_privilege('jarvis_runtime',current_database(),'CONNECT')
    """,
    )
    if ready != "t":
        raise RuntimeError(
            "database privileges, locale, timezone or vector are incompatible"
        )
    if database == stage:
        postgres("postgres", f"ALTER DATABASE {stage} RENAME TO jarvis")
    # Authentication rules can be specific to the public database name.
    for role in (MIGRATOR, RUNTIME):
        authenticate("jarvis", role, passwords[role])

    password = passwords[MEMORY]
    if MEMORY not in roles:
        if password is None:
            password = credential(MEMORY, create=True)
        postgres(
            "jarvis",
            f"""{QUIET}
            CREATE ROLE {MEMORY} LOGIN PASSWORD '{password}';
            GRANT CONNECT ON DATABASE jarvis TO {MEMORY}; COMMIT;
        """,
        )
    authenticate("jarvis", MEMORY, password)
    memory_identity()


if __name__ == "__main__":
    try:
        bootstrap()
    except Exception as error:
        print(
            str(error) if type(error) is RuntimeError else type(error).__name__,
            file=sys.stderr,
        )
        sys.exit(1)
    print("Jarvis database boundary is ready.")

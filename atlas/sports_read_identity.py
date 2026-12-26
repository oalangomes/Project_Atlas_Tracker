"""Public identity of an authorized sports read, separate from private cursor revisions."""

from dataclasses import dataclass
from hashlib import sha256
from importlib.abc import MetaPathFinder
from importlib.machinery import PathFinder, SourceFileLoader
import json
from pathlib import Path
import sqlite3
import sys


_BOOTSTRAP_CODE = sys._getframe().f_code
CONTRACT = 1
FIELDS = ("scope", "policy", "contract", "build", "data")
HEADER = "X-Atlas-Sports-Read-Identity"
IDENTITY_SCHEMA = {
    "type": "object", "required": list(FIELDS), "additionalProperties": False,
    "properties": {field: ({"const": CONTRACT} if field == "contract" else {"type": ["string", "null"]})
                   for field in FIELDS},
}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"),
                             allow_nan=False).encode("ascii")).hexdigest()


def compare_identity(left: dict, right: dict) -> str:
    """Assess public records in access and scope order before comparing revisions."""
    if not isinstance(left, dict) or not isinstance(right, dict):
        return "unverified"
    for field in FIELDS:
        expected = int if field == "contract" else str
        if any(type(item.get(field)) is not expected or not item[field] for item in (left, right)):
            return "unverified"
        if left[field] != right[field]:
            return field + "_mismatch"
        if field == "contract" and left[field] != CONTRACT:
            return "unverified"
    return "comparable"


class _VerifiedSourceLoader(SourceFileLoader):
    def __init__(self, fullname, pathname, manifest):
        super().__init__(fullname, pathname)
        self._manifest = manifest

    def get_code(self, fullname):
        try:
            source = self.get_data(self.path)
        except OSError:
            self._manifest.invalidate()
            raise
        self._manifest.verify(self.path, source)
        # Compile the very bytes that were checked, including on lazy imports.
        return self.source_to_code(source, self.path)


class RuntimeManifest(MetaPathFinder):
    """Pin a startup source manifest and check code bytes as project modules load."""

    def __init__(self, root, packages, *, bootstrap=(), entry_files=(), executing=None):
        self.root = root.resolve()
        self.packages = packages
        self._files = {}
        self._modules = set()
        self.build = None
        try:
            source_files = set(self.root / name for name in entry_files)
            for package in packages:
                files = list((self.root / package).rglob("*.py"))
                if not files:
                    return
                source_files.update(files)
            if executing and not executing.keys() <= source_files:
                return
            for path in source_files:
                if path.resolve() != path:
                    return
                source = path.read_bytes()
                code = executing.get(path) if executing else None
                if code is not None and compile(source, code.co_filename, "exec", dont_inherit=True) != code:
                    return
                self._files[path] = sha256(source).hexdigest()
                parts = path.relative_to(self.root).with_suffix("").parts
                self._modules.add(".".join(parts[:-1] if parts[-1] == "__init__" else parts))
        except (OSError, SyntaxError, ValueError):
            return
        if any(name.split(".")[0] in packages and name not in bootstrap for name in sys.modules.copy()):
            return
        self.build = _digest({
            "sources": {path.relative_to(self.root).as_posix(): digest for path, digest in self._files.items()},
            "python": [sys.implementation.name, *sys.version_info[:3], sys.flags.optimize],
            "sqlite": sqlite3.sqlite_version,
        })

    def invalidate(self):
        self.build = None

    def verify(self, filename, source):
        if self._files.get(Path(filename)) != sha256(source).hexdigest():
            self.invalidate()

    def find_spec(self, fullname, path=None, target=None):
        if self.build is None or fullname.split(".")[0] not in self.packages:
            return None
        spec = PathFinder.find_spec(fullname, path, target)
        if spec is None:
            if fullname in self._modules:
                self.invalidate()
            return None
        if spec.loader is None and fullname in self.packages:
            return spec  # A namespace package has no executable code.
        if not isinstance(spec.loader, SourceFileLoader):
            self.invalidate()
            return None
        spec.loader = _VerifiedSourceLoader(fullname, spec.origin, self)
        return spec


_runtime = None


def start_runtime():
    """Call before application imports in the desktop and MCP entry points."""
    global _runtime
    if _runtime is None:
        root = Path(__file__).resolve().parents[1]
        package_code = getattr(sys.modules.get("atlas"), "_INITIALIZER_CODE", None)
        executing = {Path(__file__).resolve(): _BOOTSTRAP_CODE, root / "atlas" / "__init__.py": package_code}
        caller = sys._getframe(1).f_code
        caller_path = Path(caller.co_filename).resolve()
        if caller_path in (root / "run.py", root / "scripts" / "atlas_sports_mcp.py"):
            executing[caller_path] = caller
        scripts = sys.modules.get("scripts")
        bootstrap = (__name__,) + (("atlas",) if package_code is not None else ())
        if scripts is None or getattr(scripts, "__file__", None) is None:
            bootstrap += ("scripts",)
        _runtime = RuntimeManifest(root, ("atlas", "scripts"), bootstrap=bootstrap, entry_files=("run.py",),
                                   executing=executing)
        if _runtime.build is not None:
            sys.meta_path.insert(0, _runtime)


def runtime_build():
    return _runtime.build if _runtime is not None else None


def read_policy(*, career, ceiling, private_fields, player, presentation, assessment=False, options=None):
    # The caller must have admitted the read and resolved its effective profile.
    if presentation is None:
        return None
    return _digest(["sports-policy", career, ceiling, private_fields, player, presentation, assessment, options])


def _file_key(path):
    info = path.stat()
    if not info.st_ino:
        raise ValueError("file_identity_unavailable")
    return info.st_dev, info.st_ino


@dataclass(frozen=True)
class SourceBinding:
    """Private proof of the physical authority and H connection selected by the reader."""

    authority: object
    generation: object
    workspace: str
    registry_key: tuple
    database_key: tuple

    @classmethod
    def capture(cls, authority, generation, database, workspace=None):
        if generation is None or authority is None or generation.format != "H":
            return None
        try:
            admitted_workspace = authority.workspace_id()
            if database.resolve() != generation.path or (workspace is not None and admitted_workspace != workspace):
                return None
            binding = cls(authority, generation, admitted_workspace, _file_key(authority.registry), _file_key(database))
            return binding if binding.current() else None
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return None

    def current(self):
        try:
            return (self.authority.current() == self.generation
                    and _file_key(self.authority.registry) == self.registry_key
                    and _file_key(self.generation.path) == self.database_key)
        except (OSError, sqlite3.Error, ValueError, RuntimeError):
            return False

    def scope(self, cut):
        return _digest(["sports-scope", self.workspace, self.registry_key, self.database_key,
                        self.generation.format, self.generation.epoch, cut])

    def owns(self, conn):
        try:
            return any(name == "main" and filename and Path(filename).resolve() == self.generation.path
                       for _, name, filename in conn.execute("PRAGMA database_list"))
        except (OSError, sqlite3.Error):
            return False


def public_identity(conn, *, binding, career, season, snapshot, profile, policy, build):
    """Resolve a public scope and, where covered, every source used by this read."""
    identity = dict(contract=CONTRACT, build=build, policy=policy, scope=None, data=None)
    if binding is None or not conn.in_transaction or not binding.owns(conn) or not binding.current():
        return identity
    cut = conn.execute("""SELECT career_id,managed_team_ea_id,season_index,id,import_sequence,career_date,
                          content_hash,managed_team_name,managed_completed_fixture_count,schema_version,exporter_version
                          FROM snapshots WHERE id=? AND career_id=? AND season_index=?""",
                       (snapshot, career, season)).fetchone()
    if cut is None or any(value is None or value == "" for value in cut[:7]):
        return identity
    scope = binding.scope(tuple(cut[:6]))
    data = None
    if profile == "career_context":
        row = conn.execute("""SELECT public_id,display_name,initial_team_ea_id,initial_team_name
                              FROM careers WHERE id=?""", (career,)).fetchone()
        if row is not None:
            data = _digest(["career_context", tuple(cut), tuple(row)])
    # A change in the authority after resolving the cut invalidates the proof.
    if binding.current():
        identity.update(scope=scope, data=data)
    return identity

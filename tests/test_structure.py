import ast
import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
IMPORT_WORKERS = min(6, os.cpu_count() or 1)

_IGNORED_DIRECTORIES = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "venv",
}

_IMPORT_ENVIRONMENT_VARIABLES = {
    "APPDATA",
    "COMSPEC",
    "HOME",
    "LOCALAPPDATA",
    "PATH",
    "PATHEXT",
    "SYSTEMDRIVE",
    "SYSTEMROOT",
    "TEMP",
    "TMP",
    "USERPROFILE",
    "WINDIR",
}

_SAFE_IMPORT_CODE = r"""
import importlib
import inspect
import os
from pathlib import Path
import socket
import subprocess
import sys
import sysconfig
import threading
import time
import webbrowser


def _blocked(*args, **kwargs):
    raise RuntimeError("side effect blocked during import")


def _is_project_call():
    project_root = Path.cwd().resolve()
    dependency_paths = {
        Path(path).resolve()
        for key in ("purelib", "platlib")
        if (path := sysconfig.get_paths().get(key))
    }
    frame = inspect.currentframe()
    try:
        while frame is not None:
            filename = frame.f_code.co_filename
            if not filename.startswith("<"):
                try:
                    path = Path(filename).resolve()
                    # The dependencies come first: a virtual environment is often
                    # inside the folder of the project.
                    if any(
                        path == dependency
                        or dependency in path.parents
                        for dependency in dependency_paths
                    ):
                        return False
                    if path == project_root or project_root in path.parents:
                        return True
                except (OSError, RuntimeError, ValueError):
                    pass
            frame = frame.f_back
        return False
    finally:
        del frame


def _guard_project_call(function):
    def guarded(*args, **kwargs):
        if _is_project_call():
            return _blocked()
        return function(*args, **kwargs)
    return guarded


def _install_guards():
    for name in (
        "create_connection",
        "getaddrinfo",
        "gethostbyaddr",
        "gethostbyname",
        "gethostbyname_ex",
    ):
        setattr(socket, name, _blocked)
    for name in ("bind", "connect", "connect_ex", "listen"):
        setattr(socket.socket, name, _blocked)

    for name in ("Popen", "call", "check_call", "check_output", "run"):
        setattr(
            subprocess,
            name,
            _guard_project_call(getattr(subprocess, name)),
        )

    for name in ("open", "open_new", "open_new_tab"):
        setattr(
            webbrowser,
            name,
            _guard_project_call(getattr(webbrowser, name)),
        )
    if hasattr(os, "startfile"):
        os.startfile = _guard_project_call(os.startfile)

    threading.Thread.start = _guard_project_call(
        threading.Thread.start
    )
    time.sleep = _guard_project_call(time.sleep)

    try:
        import win32print
    except ImportError:
        win32print = None
    if win32print is not None:
        for name in (
            "ClosePrinter",
            "EndDocPrinter",
            "EndPagePrinter",
            "EnumPrinters",
            "GetDefaultPrinter",
            "OpenPrinter",
            "SetDefaultPrinter",
            "StartDocPrinter",
            "StartPagePrinter",
            "WritePrinter",
        ):
            if hasattr(win32print, name):
                setattr(win32print, name, _blocked)


try:
    _install_guards()
    importlib.import_module(sys.argv[1])
except BaseException as error:
    print(type(error).__name__)
    raise SystemExit(1)
"""


class UnsupportedDynamicImportError(ValueError):
    pass


def _run_git(*arguments):
    try:
        return subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), *arguments],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        return None


def _git_python_files():
    try:
        git_root = _run_git("rev-parse", "--show-toplevel")
        if git_root is None or git_root.returncode != 0:
            return None
        if Path(git_root.stdout.strip()).resolve() != PROJECT_ROOT.resolve():
            return None

        result = _run_git(
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
            "*.py",
        )
        if result is None or result.returncode != 0:
            return None
        return tuple(
            sorted(Path(line) for line in result.stdout.splitlines() if line.strip())
        )
    except OSError, ValueError:
        return None


def _filesystem_python_files():
    files = []
    for path in PROJECT_ROOT.rglob("*.py"):
        relative_path = path.relative_to(PROJECT_ROOT)
        if any(part in _IGNORED_DIRECTORIES for part in relative_path.parts):
            continue
        files.append(relative_path)
    return tuple(sorted(files))


def _relative_python_paths():
    git_files = _git_python_files()
    if git_files is not None:
        return git_files
    return _filesystem_python_files()


def _path_to_module(path):
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    if not parts or not all(part.isidentifier() for part in parts):
        return None
    return ".".join(parts)


def _production_sources():
    sources = {}
    packages = set()
    for path in _relative_python_paths():
        if path.parts[0] == "tests":
            continue
        module = _path_to_module(path)
        if module is None:
            raise ValueError(f"Python path cannot be imported: {path.as_posix()}")
        if module in sources:
            raise ValueError(f"Duplicated Python module: {module}")
        sources[module] = (PROJECT_ROOT / path).read_text(encoding="utf-8-sig")
        if path.stem == "__init__":
            packages.add(module)
    return sources, packages


def _import_environment():
    environment = {}
    for name in _IMPORT_ENVIRONMENT_VARIABLES:
        value = os.environ.get(name)
        if value is not None:
            environment[name] = value
    environment.update(
        {
            "PYTHON_DOTENV_DISABLED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
        }
    )
    return environment


def _is_type_checking_guard(test):
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute)
        and isinstance(test.value, ast.Name)
        and test.value.id == "typing"
        and test.attr == "TYPE_CHECKING"
    )


def _is_main_guard(test):
    if not isinstance(test, ast.Compare):
        return False
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    if len(test.comparators) != 1:
        return False
    left = test.left
    right = test.comparators[0]
    return (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    ) or (
        isinstance(right, ast.Name)
        and right.id == "__name__"
        and isinstance(left, ast.Constant)
        and left.value == "__main__"
    )


class _DynamicImportDetector(ast.NodeVisitor):
    def __init__(self, module):
        self.module = module

    def visit_Lambda(self, node):
        return

    def visit_Call(self, node):
        name = None
        if isinstance(node.func, ast.Name):
            name = node.func.id
        elif isinstance(node.func, ast.Attribute) and isinstance(
            node.func.value, ast.Name
        ):
            name = f"{node.func.value.id}.{node.func.attr}"
        if name in {"__import__", "eval", "exec", "importlib.import_module"}:
            raise UnsupportedDynamicImportError(
                f"Dynamic import at import time: {self.module}"
            )
        self.generic_visit(node)


def _check_dynamic_imports(module, *expressions):
    detector = _DynamicImportDetector(module)
    for expression in expressions:
        if expression is not None:
            detector.visit(expression)


def _existing_prefixes(name, modules, current_module=None):
    parts = name.split(".") if name else []
    prefixes = set()
    for index in range(1, len(parts) + 1):
        prefix = ".".join(parts[:index])
        if prefix not in modules:
            continue
        if prefix == current_module and prefix != name:
            continue
        prefixes.add(prefix)
    return prefixes


def _relative_import_base(node, current_module, packages):
    if node.level == 0:
        return node.module or ""
    current_package = (
        current_module
        if current_module in packages
        else current_module.rpartition(".")[0]
    )
    parts = current_package.split(".") if current_package else []
    levels_up = node.level - 1
    if levels_up > len(parts):
        return None
    parts = parts[: len(parts) - levels_up]
    if node.module:
        parts.extend(node.module.split("."))
    return ".".join(part for part in parts if part)


def _import_from_edges(node, current_module, modules, packages):
    base = _relative_import_base(node, current_module, packages)
    if base is None:
        return set()
    edges = _existing_prefixes(base, modules, current_module)
    for alias in node.names:
        candidate = f"{base}.{alias.name}" if base else alias.name
        if candidate in modules:
            edges.add(candidate)
    return edges


def _walk_import_time(statements, module, modules, packages, edges):
    for statement in statements:
        if isinstance(statement, ast.Import):
            for alias in statement.names:
                edges.update(_existing_prefixes(alias.name, modules, module))
            continue
        if isinstance(statement, ast.ImportFrom):
            edges.update(
                _import_from_edges(
                    statement,
                    module,
                    modules,
                    packages,
                )
            )
            continue
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            expressions = [
                *statement.decorator_list,
                *statement.args.defaults,
                *(value for value in statement.args.kw_defaults if value),
                statement.returns,
            ]
            _check_dynamic_imports(module, *expressions)
            continue
        if isinstance(statement, ast.ClassDef):
            _check_dynamic_imports(
                module,
                *statement.decorator_list,
                *statement.bases,
                *(keyword.value for keyword in statement.keywords),
            )
            _walk_import_time(
                statement.body,
                module,
                modules,
                packages,
                edges,
            )
            continue
        if isinstance(statement, ast.If):
            _check_dynamic_imports(module, statement.test)
            if _is_type_checking_guard(statement.test):
                branches: tuple[list[ast.stmt], ...] = (statement.orelse,)
            elif _is_main_guard(statement.test):
                branches = (statement.orelse,)
            else:
                branches = (statement.body, statement.orelse)
            for branch in branches:
                _walk_import_time(
                    branch,
                    module,
                    modules,
                    packages,
                    edges,
                )
            continue
        if isinstance(statement, (ast.For, ast.AsyncFor)):
            _check_dynamic_imports(module, statement.iter)
            branches = (statement.body, statement.orelse)
        elif isinstance(statement, ast.While):
            _check_dynamic_imports(module, statement.test)
            branches = (statement.body, statement.orelse)
        elif isinstance(statement, (ast.With, ast.AsyncWith)):
            _check_dynamic_imports(
                module,
                *(item.context_expr for item in statement.items),
            )
            branches = (statement.body,)
        elif isinstance(statement, (ast.Try, ast.TryStar)):
            branches = (
                statement.body,
                *(handler.body for handler in statement.handlers),
                statement.orelse,
                statement.finalbody,
            )
        elif isinstance(statement, ast.Match):
            _check_dynamic_imports(module, statement.subject)
            branches = tuple(case.body for case in statement.cases)
        else:
            _check_dynamic_imports(module, statement)
            continue
        for branch in branches:
            _walk_import_time(
                branch,
                module,
                modules,
                packages,
                edges,
            )


def _build_import_graph(sources, packages=()):
    modules = set(sources)
    packages = set(packages)
    graph: dict[str, set[str]] = {module: set() for module in modules}
    for module in sorted(modules):
        tree = ast.parse(sources[module], filename=module)
        _walk_import_time(
            tree.body,
            module,
            modules,
            packages,
            graph[module],
        )
    return graph


def _find_cycle(graph):
    states = {module: 0 for module in graph}
    stack: list[str] = []
    positions = {}

    def visit(module):
        states[module] = 1
        positions[module] = len(stack)
        stack.append(module)

        for destination in sorted(graph[module]):
            if destination not in states:
                continue
            if states[destination] == 0:
                cycle = visit(destination)
                if cycle is not None:
                    return cycle
            elif states[destination] == 1:
                return stack[positions[destination] :] + [destination]

        stack.pop()
        positions.pop(module)
        states[module] = 2
        return None

    for module in sorted(graph):
        if states[module] == 0:
            cycle = visit(module)
            if cycle is not None:
                return cycle
    return None


class PythonStructureTests(unittest.TestCase):
    def test_python_files_compile(self):
        for path in _relative_python_paths():
            with self.subTest(file=path.as_posix()):
                source = (PROJECT_ROOT / path).read_text(encoding="utf-8-sig")
                compile(source, path.as_posix(), "exec")

    def test_production_modules_are_importable(self):
        sources, _ = _production_sources()
        environment = _import_environment()

        def import_module(module):
            try:
                return subprocess.run(
                    [sys.executable, "-B", "-c", _SAFE_IMPORT_CODE, module],
                    cwd=PROJECT_ROOT,
                    env=environment,
                    capture_output=True,
                    text=True,
                    timeout=30,
                    shell=False,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                return None

        modules = sorted(sources)
        with ThreadPoolExecutor(max_workers=IMPORT_WORKERS) as executor:
            results = list(executor.map(import_module, modules))

        for module, result in zip(modules, results):
            with self.subTest(module=module):
                if result is None:
                    self.fail(f"import timed out: {module}")
                if result.returncode != 0:
                    lines = result.stdout.strip().splitlines()
                    reason = lines[-1] if lines else "unidentified failure"
                    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", reason):
                        reason = "unidentified failure"
                    self.fail(
                        f"import failed: {module}; code {result.returncode}; {reason}"
                    )

    @unittest.skipUnless(sys.platform == "win32", "the system query is of Windows")
    def test_slow_system_query_of_a_dependency_is_not_a_side_effect(self):
        # When the query of the version fails, Python runs "ver" instead.
        failing_query = (
            "import platform\n"
            "def _fail(*args, **kwargs): raise OSError('busy')\n"
            "platform._wmi_query = _fail\n"
        )
        result = subprocess.run(
            [sys.executable, "-B", "-c", failing_query + _SAFE_IMPORT_CODE]
            + ["config.settings"],
            cwd=PROJECT_ROOT,
            env=_import_environment(),
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_internal_imports_have_no_cycles(self):
        sources, packages = _production_sources()
        cycle = _find_cycle(_build_import_graph(sources, packages))
        self.assertIsNone(
            cycle,
            "Internal cycle: " + " -> ".join(cycle or ()),
        )

    def test_cycle_detector(self):
        cases = {
            "acyclic": (
                {"a": {"b"}, "b": set()},
                None,
            ),
            "two modules": (
                {"a": {"b"}, "b": {"a"}},
                ["a", "b", "a"],
            ),
            "three modules": (
                {"a": {"b"}, "b": {"c"}, "c": {"a"}},
                ["a", "b", "c", "a"],
            ),
            "self-loop": (
                {"a": {"a"}},
                ["a", "a"],
            ),
        }
        for name, (graph, expected) in cases.items():
            with self.subTest(case=name):
                self.assertEqual(_find_cycle(graph), expected)

    def test_import_time_scope(self):
        modules = {
            "app",
            "class_module",
            "function",
            "method",
            "module",
            "runtime_else",
            "type_only",
        }
        sources = {module: "" for module in modules}
        sources["app"] = """
import module

class Example:
    import class_module

    def method(self):
        import method

def function():
    import function
    importlib.import_module("method")

from typing import TYPE_CHECKING
if TYPE_CHECKING:
    import type_only
else:
    import runtime_else
"""
        graph = _build_import_graph(sources)
        self.assertEqual(graph["app"], {"class_module", "module", "runtime_else"})

        dynamic_imports = (
            '__import__("module")',
            'importlib.import_module("module")',
            'exec("import module")',
            'eval("__import__(module)")',
        )
        for source in dynamic_imports:
            with self.subTest(dynamic_import=source.split("(", 1)[0]):
                with self.assertRaises(UnsupportedDynamicImportError):
                    _build_import_graph({"app": source, "module": ""})

    def test_import_resolution(self):
        sources = {
            "app": """
import package.module as alias
from package.module import Class as Alias
from package import submodule
from package import symbol
""",
            "package": "",
            "package.module": "",
            "package.submodule": "",
        }
        graph = _build_import_graph(sources, {"package"})
        self.assertEqual(
            graph["app"],
            {"package", "package.module", "package.submodule"},
        )
        self.assertNotIn("package.module.Class", graph["app"])

        own_prefix_cases = {
            "package root": (
                {
                    "package": "import package.submodule",
                    "package.submodule": "",
                },
                {"package"},
                "package",
                {"package.submodule"},
            ),
            "package nested": (
                {
                    "package": "",
                    "package.sub": "import package.sub.module",
                    "package.sub.module": "",
                },
                {"package", "package.sub"},
                "package.sub",
                {"package", "package.sub.module"},
            ),
            "explicit self-import": (
                {"module": "import module"},
                set(),
                "module",
                {"module"},
            ),
        }
        for name, (
            case_sources,
            case_packages,
            source_module,
            expected,
        ) in own_prefix_cases.items():
            with self.subTest(case=name):
                case_graph = _build_import_graph(case_sources, case_packages)
                self.assertEqual(case_graph[source_module], expected)
                if name == "explicit self-import":
                    self.assertEqual(
                        _find_cycle(case_graph),
                        ["module", "module"],
                    )

        relative_sources = {
            "root": "",
            "root.core": "",
            "root.core.x": "",
            "root.package": "",
            "root.package.consumer": """
from . import submodule
from .module import Class
from ..core import x
""",
            "root.package.module": "",
            "root.package.submodule": "",
        }
        relative_graph = _build_import_graph(
            relative_sources,
            {"root", "root.core", "root.package"},
        )
        self.assertEqual(
            relative_graph["root.package.consumer"],
            {
                "root",
                "root.core",
                "root.core.x",
                "root.package",
                "root.package.module",
                "root.package.submodule",
            },
        )
        self.assertEqual(_path_to_module(Path("main.py")), "main")
        self.assertEqual(
            _path_to_module(Path("package/module.py")),
            "package.module",
        )
        self.assertEqual(
            _path_to_module(Path("package/__init__.py")),
            "package",
        )


if __name__ == "__main__":
    unittest.main()

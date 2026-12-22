import ast
import re
import subprocess
import sys
import unittest
from pathlib import Path

from services.item_reader import ENGINES

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REQUIREMENTS = PROJECT_ROOT / "requirements.txt"
REQUIREMENTS_DEV = PROJECT_ROOT / "requirements-dev.txt"
REQUIREMENTS_LOCK = PROJECT_ROOT / "requirements-lock.txt"

# Only the tools use these; the program itself never imports them.
DEV_DEPENDENCIES = {
    "mypy",
    "pandas-stubs",
    "pillow",
    "pip-audit",
    "pyinstaller",
    "ruff",
    "types-openpyxl",
    "types-pywin32",
    "types-requests",
    "uv",
}

DIRECT_DEPENDENCIES = {
    "keyring",
    "odfpy",
    "openpyxl",
    "pandas",
    "pypdf",
    "pyside6",
    "python-dotenv",
    "pywin32",
    "requests",
    "xlrd",
}

MODULE_TO_PACKAGE = {
    "PIL": "pillow",
    "PySide6": "pyside6",
    "dotenv": "python-dotenv",
    "keyring": "keyring",
    "openpyxl": "openpyxl",
    "pandas": "pandas",
    "pypdf": "pypdf",
    "requests": "requests",
    "win32print": "pywin32",
}

ENGINE_TO_PACKAGE = {
    "odf": "odfpy",
    "openpyxl": "openpyxl",
    "xlrd": "xlrd",
}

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


def _normalize_package_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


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


def _python_files():
    return [PROJECT_ROOT / path for path in _relative_python_paths()]


def _internal_modules():
    modules = set()
    for path in _relative_python_paths():
        if len(path.parts) == 1:
            modules.add(path.stem)
        else:
            modules.add(path.parts[0])
    return modules


def _python_trees():
    for path in _python_files():
        yield ast.parse(
            path.read_text(encoding="utf-8-sig"),
            filename=str(path),
        )


def _imported_modules(trees):
    modules: set[str] = set()
    for tree in trees:
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])
    return modules


def _declared_engines():
    engines: set[str] = set(ENGINES.values())
    for tree in _python_trees():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for keyword in node.keywords:
                if (
                    keyword.arg == "engine"
                    and isinstance(keyword.value, ast.Constant)
                    and isinstance(keyword.value.value, str)
                ):
                    engines.add(keyword.value.value)
    return engines


REQUIREMENT_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)\s*"
    r"(?P<operator>==|>=|<=|~=|!=|>|<)?\s*"
    r"(?P<version>[A-Za-z0-9][A-Za-z0-9_.+!*-]*)?\s*"
    r"(?:;\s*(?P<marker>.+))?$"
)
WINDOWS_MARKER_PATTERN = re.compile(r"""^platform_system\s*==\s*(["'])Windows\1$""")


def _parse_manifest(text):
    requirements = []
    for line in text.splitlines():
        content = line.split("#", 1)[0].strip()
        if not content:
            continue

        lowercase_content = content.lower()
        external_sources = ("http://", "https://", "git+", "file:")
        absolute_path = re.search(
            r"(?:^|[=\s])(?:[A-Za-z]:[\\/]|/|\\\\)",
            content,
        )
        if (
            any(source in lowercase_content for source in external_sources)
            or "@" in content
            or absolute_path
        ):
            raise ValueError("External sources and local paths are not allowed.")

        match = REQUIREMENT_PATTERN.fullmatch(content)
        if match is None:
            raise ValueError("Invalid requirement line.")

        operator = match.group("operator")
        version = match.group("version")
        if operator != "==" or not version:
            raise ValueError("Requirements must use an exact pin.")

        requirements.append(
            {
                "name": _normalize_package_name(match.group("name")),
                "operator": operator,
                "version": version,
                "marker": match.group("marker"),
            }
        )

    return requirements


def _validate_manifest(text):
    requirements = _parse_manifest(text)
    names = [requirement["name"] for requirement in requirements]

    if len(names) != len(set(names)):
        raise ValueError("Duplicated requirement.")
    if set(names) != DIRECT_DEPENDENCIES:
        raise ValueError("Unexpected set of direct requirements.")

    for requirement in requirements:
        name = requirement["name"]
        marker = requirement["marker"]
        if name == "pywin32":
            if not marker or not WINDOWS_MARKER_PATTERN.fullmatch(marker):
                raise ValueError("Invalid platform marker for pywin32.")
        elif marker:
            raise ValueError("Unexpected marker in a cross-platform requirement.")

    return {requirement["name"]: requirement for requirement in requirements}


def _validate_dev_manifest(text):
    lines = [line.split("#", 1)[0].strip() for line in text.splitlines()]
    if lines.count("-r requirements.txt") != 1:
        raise ValueError("The dev manifest must include the runtime once.")
    lines.remove("-r requirements.txt")

    requirements = _parse_manifest("\n".join(lines))
    names = [requirement["name"] for requirement in requirements]
    if len(names) != len(set(names)) or set(names) != DEV_DEPENDENCIES:
        raise ValueError("Unexpected set of development requirements.")
    if any(requirement["marker"] for requirement in requirements):
        raise ValueError("Unexpected marker in a development requirement.")
    return {requirement["name"]: requirement for requirement in requirements}


LOCK_PATTERN = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9_.-]*)==(?P<version>[A-Za-z0-9_.+!-]+)"
    r"(?:\s*;\s*[^\\]+?)?"
    r"(?:\s+--hash=sha256:[0-9a-f]{64})+$"
)


def _parse_lock(text):
    """Return the versions of each package; one may differ between systems."""
    versions: dict[str, set[str]] = {}
    for line in text.replace("\\\n", " ").splitlines():
        content = line.strip()
        if not content or content.startswith("#"):
            continue
        match = LOCK_PATTERN.fullmatch(content)
        if match is None:
            raise ValueError(f"Locked without a version or a hash: {content[:60]}")
        name = _normalize_package_name(match.group("name"))
        versions.setdefault(name, set()).add(match.group("version"))
    return versions


def _validate_lock(text, direct_requirements):
    locked = _parse_lock(text)
    for name, requirement in direct_requirements.items():
        if locked.get(name) != {requirement["version"]}:
            raise ValueError(f"The lock file is out of date: {name}")


class DependencyManifestTests(unittest.TestCase):
    def test_manifest_has_exact_content(self):
        text = REQUIREMENTS.read_text(encoding="utf-8")
        manifest = _validate_manifest(text)
        self.assertEqual(set(manifest), DIRECT_DEPENDENCIES)

        def replace_requirement(name, new_line):
            lines = []
            replaced = False
            for line in text.splitlines():
                match = re.match(r"[A-Za-z0-9_.-]+", line.strip())
                line_name = _normalize_package_name(match.group(0)) if match else None
                if line_name == name:
                    lines.append(new_line)
                    replaced = True
                else:
                    lines.append(line)
            self.assertTrue(replaced)
            return "\n".join(lines)

        invalid_cases = (
            *(
                replace_requirement("requests", f"requests{operator}2")
                for operator in (">=", "<=", "~=", ">", "<", "!=")
            ),
            replace_requirement("requests", "requests"),
            text + "\nnumpy==1.0",
            replace_requirement("pywin32", "pywin32==test_version"),
            replace_requirement(
                "pywin32",
                'pywin32==test_version; platform_system == "Linux"',
            ),
            replace_requirement(
                "requests",
                'requests==test_version; python_version > "3"',
            ),
            replace_requirement(
                "requests",
                "requests @ https://example.invalid/package.whl",
            ),
            replace_requirement(
                "requests",
                "git+https://example.invalid/repository.git",
            ),
            replace_requirement("requests", "file:///file"),
            replace_requirement("requests", r"C:\some\file"),
            replace_requirement("requests", "/some/path"),
        )
        for case in invalid_cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    _validate_manifest(case)

        manifest_with_new_version = replace_requirement(
            "requests",
            "requests==new_test_version",
        )
        _validate_manifest(manifest_with_new_version)

    def test_manifest_covers_external_imports_and_engines(self):
        external_modules = (
            _imported_modules(_python_trees())
            - set(sys.stdlib_module_names)
            - _internal_modules()
        )

        unknown_modules = external_modules - MODULE_TO_PACKAGE.keys()
        self.assertEqual(unknown_modules, set())

        required_packages = {
            _normalize_package_name(MODULE_TO_PACKAGE[module])
            for module in external_modules
        }
        required_packages.update(
            _normalize_package_name(ENGINE_TO_PACKAGE[engine])
            for engine in _declared_engines()
            if engine in ENGINE_TO_PACKAGE
        )

        manifest = _validate_manifest(REQUIREMENTS.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest), required_packages - DEV_DEPENDENCIES)

    def test_only_the_tools_import_development_packages(self):
        for path in _relative_python_paths():
            if path.parts[0] == "tools":
                continue
            tree = ast.parse((PROJECT_ROOT / path).read_text(encoding="utf-8-sig"))
            packages = {
                MODULE_TO_PACKAGE.get(module) for module in _imported_modules([tree])
            }
            with self.subTest(file=path.as_posix()):
                self.assertEqual(packages & DEV_DEPENDENCIES, set())

    def test_dev_manifest_adds_only_the_tools(self):
        manifest = _validate_dev_manifest(REQUIREMENTS_DEV.read_text(encoding="utf-8"))
        self.assertEqual(set(manifest), DEV_DEPENDENCIES)
        self.assertEqual(DEV_DEPENDENCIES & DIRECT_DEPENDENCIES, set())

    def test_dev_manifest_rejects_invalid_contracts(self):
        valid = REQUIREMENTS_DEV.read_text(encoding="utf-8")
        ruff = next(line for line in valid.splitlines() if line.startswith("ruff"))
        invalid_cases = (
            valid.replace("-r requirements.txt\n", ""),
            valid.replace("-r requirements.txt", "-r other-requirements.txt"),
            valid.replace("-r requirements.txt", "-r C:\\requirements.txt"),
            valid.replace(ruff, ""),
            valid.replace(ruff, "ruff"),
            valid.replace(ruff, ruff.replace("==", ">=")),
            valid.replace(ruff, "ruff @ https://example.invalid/ruff.whl"),
            valid.replace(ruff, "git+https://example.invalid/ruff.git"),
            valid + "pytest==1.0\n",
            valid + ruff,
        )

        for case in invalid_cases:
            with self.subTest(case=case):
                with self.assertRaises(ValueError):
                    _validate_dev_manifest(case)


class DependencyLockTests(unittest.TestCase):
    def setUp(self):
        self.lock = REQUIREMENTS_LOCK.read_text(encoding="utf-8")
        self.direct = {
            **_validate_manifest(REQUIREMENTS.read_text(encoding="utf-8")),
            **_validate_dev_manifest(REQUIREMENTS_DEV.read_text(encoding="utf-8")),
        }

    def test_lock_has_every_direct_dependency_with_the_same_version(self):
        _validate_lock(self.lock, self.direct)

    def test_lock_rejects_another_version_of_a_direct_dependency(self):
        version = self.direct["requests"]["version"]
        changed = self.lock.replace(f"\nrequests=={version} ", "\nrequests==0.0.1 ")
        self.assertNotEqual(changed, self.lock)
        with self.assertRaisesRegex(ValueError, "out of date: requests"):
            _validate_lock(changed, self.direct)

    def test_lock_rejects_a_missing_direct_dependency(self):
        with self.assertRaisesRegex(ValueError, "out of date"):
            _validate_lock("", self.direct)

    def test_lock_rejects_a_package_without_a_hash(self):
        one_hash = "example==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\n"
        self.assertEqual(_parse_lock(one_hash), {"example": {"1.0"}})
        for case in (
            "example==1.0\n",
            'example==1.0 ; sys_platform == "win32"\n',
            one_hash.replace("a" * 64, "a" * 63),
            one_hash.replace("==1.0", ">=1.0"),
        ):
            with self.subTest(case=case):
                with self.assertRaisesRegex(ValueError, "without a version or a hash"):
                    _parse_lock(case)


if __name__ == "__main__":
    unittest.main()

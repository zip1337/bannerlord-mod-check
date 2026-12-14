#!/usr/bin/env python3
"""Checks Mount & Blade II: Bannerlord modules for packaging mistakes before they reach players.

Usage: bannerlord-mod-check [options] PATH [PATH ...]
PATH is a module folder, a SubModule.xml file, or a folder that is searched for modules.
"""
import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from xml.parsers import expat

__version__ = "1.0.0"

# a = alpha, b = beta, e = early access, v = release, d = development
VERSION = re.compile(r"[abevd]\d+\.\d+\.\d+(?:\.\d+)?")
# Dependency versions may use * for "any", as in v1.2.*
VERSION_PATTERN = re.compile(r"[abevd](?:\d+|\*)(?:\.(?:\d+|\*)){0,3}|\*")
BOOLEAN_TAGS = ("DefaultModule", "SingleplayerModule", "MultiplayerModule", "Official")
SKIPPED_FOLDERS = {".git", ".vs", "bin", "obj", "node_modules"}


@dataclass
class Finding:
    level: str  # "error" or "warning"
    code: str
    message: str
    file: str
    line: int = 1


class Node:
    """A minimal XML element that remembers its line number."""

    def __init__(self, tag, attributes, line):
        self.tag, self.attributes, self.line, self.children = tag, attributes, line, []

    def find(self, tag):
        return next((child for child in self.children if child.tag == tag), None)

    def all(self, tag):
        return [child for child in self.children if child.tag == tag]

    def get(self, name):
        """Attribute lookup that ignores case, since mods use both value= and Value=."""
        for key, value in self.attributes.items():
            if key.lower() == name.lower():
                return value.strip()
        return None


class XmlError(Exception):
    def __init__(self, message, line):
        super().__init__(message)
        self.line = line


def parse_xml(path):
    parser = expat.ParserCreate()
    stack, roots = [], []

    def start(tag, attributes):
        node = Node(tag, attributes, parser.CurrentLineNumber)
        (stack[-1].children if stack else roots).append(node)
        stack.append(node)

    def entity(*_):
        raise XmlError("entity declarations are not allowed", parser.CurrentLineNumber)

    parser.StartElementHandler = start
    parser.EndElementHandler = lambda tag: stack.pop()
    parser.EntityDeclHandler = entity
    try:
        parser.Parse(Path(path).read_bytes(), True)
    except expat.ExpatError as e:
        raise XmlError(expat.errors.messages[e.code], e.lineno) from None
    return roots[0]


def is_placeholder(value):
    """Values such as v$version$ are filled in by the build."""
    return "$" in value or "{" in value


class ModuleChecker:
    def __init__(self, submodule_xml, expected_version=None, require_binaries=False):
        self.xml = Path(submodule_xml)
        self.root = self.xml.parent
        self.expected_version = expected_version
        self.require_binaries = require_binaries
        self.findings = []

    def report(self, level, code, message, line=1, file=None):
        path = file or self.xml
        try:
            path = os.path.relpath(path)
        except ValueError:  # another drive on Windows
            pass
        path = str(path).replace(os.sep, "/")
        self.findings.append(Finding(level, code, message, path, line))

    def error(self, *args, **kwargs):
        self.report("error", *args, **kwargs)

    def warning(self, *args, **kwargs):
        self.report("warning", *args, **kwargs)

    def run(self):
        try:
            module = parse_xml(self.xml)
        except XmlError as e:
            self.error("invalid-xml", str(e), e.line)
            return self.findings
        if module.tag != "Module":
            self.error("wrong-root", f"root element must be <Module>, found <{module.tag}>", module.line)
            return self.findings

        module_id = self.check_identity(module)
        self.check_dependencies(module, module_id)
        self.check_submodules(module)
        self.check_declared_xmls(module)
        self.check_data_files()
        self.check_bundled_game_files()
        return self.findings

    def required_value(self, parent, tag):
        node = parent.find(tag)
        value = node.get("value") if node else None
        if not value:
            self.error("missing-field", f"<{parent.tag}> needs <{tag} value=\"...\"/>", (node or parent).line)
            return None, parent.line
        return value, node.line

    def check_identity(self, module):
        self.required_value(module, "Name")
        module_id, line = self.required_value(module, "Id")
        if module_id and not is_placeholder(module_id) and re.search(r"\s", module_id):
            self.warning("id-with-spaces", f'module Id "{module_id}" contains spaces', line)

        version, line = self.required_value(module, "Version")
        if version and not is_placeholder(version):
            if not VERSION.fullmatch(version):
                self.error("bad-version", f'Version "{version}" must look like v1.2.3', line)
            elif self.expected_version and version.lstrip("abevd") != self.expected_version.lstrip("abevd"):
                self.error("version-mismatch",
                           f"Version is {version} but {self.expected_version} was expected", line)

        for tag in BOOLEAN_TAGS:
            node = module.find(tag)
            if node and (node.get("value") or "").lower() not in {"true", "false"}:
                self.error("bad-boolean", f"<{tag}> must be true or false", node.line)
        return module_id

    def check_dependencies(self, module, module_id):
        seen = {}
        section = module.find("DependedModules")
        for node in section.all("DependedModule") if section else []:
            dependency = node.get("Id")
            if not dependency:
                self.error("missing-field", "<DependedModule> needs an Id", node.line)
                continue
            if dependency == module_id:
                self.error("self-dependency", "the module depends on itself", node.line)
            if dependency in seen:
                self.warning("duplicate-dependency",
                             f'"{dependency}" is already listed on line {seen[dependency]}', node.line)
            seen.setdefault(dependency, node.line)
            version = node.get("DependentVersion")
            if version and not is_placeholder(version) and not VERSION_PATTERN.fullmatch(version):
                self.error("bad-version", f'DependentVersion "{version}" must look like v1.2.3', node.line)

    def check_submodules(self, module):
        section = module.find("SubModules")
        for node in section.all("SubModule") if section else []:
            self.required_value(node, "Name")
            class_type, line = self.required_value(node, "SubModuleClassType")
            if class_type and not is_placeholder(class_type) and "." not in class_type:
                self.warning("no-namespace",
                             f'SubModuleClassType "{class_type}" has no namespace; the game needs the full type name',
                             line)
            dll, line = self.required_value(node, "DLLName")
            if not dll or is_placeholder(dll):
                continue
            if not dll.lower().endswith(".dll"):
                self.error("bad-dll-name", f'DLLName "{dll}" must end with .dll', line)
            elif self.require_binaries and not any(self.root.glob(f"bin/*/{dll}")):
                self.error("missing-dll", f"{dll} was not found in any bin/<platform> folder", line)

    def check_declared_xmls(self, module):
        data = self.root / "ModuleData"
        section = module.find("Xmls")
        if not section or not data.is_dir():
            return
        for node in section.all("XmlNode"):
            name = node.find("XmlName")
            path = name.get("path") if name else None
            if not path:
                self.error("missing-field", "<XmlNode> needs <XmlName id=\"...\" path=\"...\"/>", node.line)
                continue
            target = data / path.replace("\\", "/")
            # The game accepts a folder, an .xml file or an .xslt patch.
            if not any(candidate.exists() for candidate in
                       (target, Path(f"{target}.xml"), Path(f"{target}.xslt"), Path(f"{target}.xsl"))):
                self.error("missing-xml", f"ModuleData/{path} does not exist", name.line)

    def check_data_files(self):
        for folder in ("ModuleData", "GUI"):
            for pattern in ("*.xml", "*.xslt"):
                for path in sorted((self.root / folder).rglob(pattern)):
                    try:
                        parse_xml(path)
                    except XmlError as e:
                        self.error("invalid-xml", str(e), e.line, file=path)

    def check_bundled_game_files(self):
        for path in sorted(self.root.glob("bin/*/TaleWorlds.*.dll")):
            self.error("bundled-game-file", f"{path.name} belongs to the game and must not be shipped with a mod",
                       file=path)


def find_modules(paths):
    """Returns every SubModule.xml under the given paths, without duplicates."""
    found = {}
    for raw in paths:
        path = Path(raw)
        if path.is_file():
            found[path.resolve()] = path
            continue
        for folder, folders, files in os.walk(path):
            folders[:] = sorted(f for f in folders if f not in SKIPPED_FOLDERS)
            for name in files:
                if name.lower() == "submodule.xml":
                    match = Path(folder) / name
                    found[match.resolve()] = match
    return list(found.values())


def escape_annotation(text):
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def print_findings(findings, output):
    if output == "json":
        print(json.dumps([asdict(f) for f in findings], indent=2))
        return
    for f in findings:
        if output == "github":
            print(f"::{f.level} file={f.file},line={f.line},title={f.code}::{escape_annotation(f.message)}")
        else:
            print(f"{f.file}:{f.line}: {f.level}: {f.message} [{f.code}]")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bannerlord-mod-check", description=__doc__.split("\n")[0])
    parser.add_argument("paths", nargs="+", metavar="PATH", help="module folder, SubModule.xml or a folder to search")
    parser.add_argument("--expect-version", metavar="VERSION", help="fail if the module has another version")
    parser.add_argument("--require-binaries", action="store_true", help="fail if a DLL named in SubModule.xml is missing")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--format", choices=("text", "github", "json"), default="text", help="output format")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    missing = [path for path in args.paths if not Path(path).exists()]
    if missing:
        parser.error(f"path not found: {', '.join(missing)}")
    modules = find_modules(args.paths)
    if not modules:
        parser.error(f"no SubModule.xml found in: {', '.join(args.paths)}")

    findings = []
    for module in modules:
        findings += ModuleChecker(module, args.expect_version, args.require_binaries).run()
    print_findings(findings, args.format)

    errors = sum(f.level == "error" for f in findings)
    warnings = len(findings) - errors
    print(f"{len(modules)} module(s) checked: {errors} error(s), {warnings} warning(s)", file=sys.stderr)
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())

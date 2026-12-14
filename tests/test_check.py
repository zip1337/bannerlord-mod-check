import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import bannerlord_mod_check as check  # noqa: E402

GOOD = """<?xml version="1.0" encoding="utf-8"?>
<Module>
  <Name value="Example"/>
  <Id value="Example"/>
  <Version value="v1.2.3"/>
  <MultiplayerModule value="true"/>
  <DependedModules>
    <DependedModule Id="Native" DependentVersion="v1.2.*"/>
  </DependedModules>
  <SubModules>
    <SubModule>
      <Name value="Example"/>
      <DLLName value="Example.dll"/>
      <SubModuleClassType value="Example.SubModule"/>
    </SubModule>
  </SubModules>
  <Xmls>
    <XmlNode><XmlName id="Items" path="items"/></XmlNode>
  </Xmls>
</Module>
"""


@pytest.fixture
def module(tmp_path):
    root = tmp_path / "Example"
    (root / "ModuleData").mkdir(parents=True)
    (root / "ModuleData/items.xml").write_text("<Items/>")
    (root / "SubModule.xml").write_text(GOOD)
    return root


def codes(root, **options):
    return [f.code for f in check.ModuleChecker(root / "SubModule.xml", **options).run()]


def edit(root, old, new):
    path = root / "SubModule.xml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))


def test_valid_module_has_no_findings(module):
    assert codes(module) == []
    assert codes(module, expected_version="v1.2.3") == []
    assert codes(module, expected_version="1.2.3") == []


@pytest.mark.parametrize("old, new, code", [
    ('<Name value="Example"/>', "", "missing-field"),
    ('<Id value="Example"/>', '<Id value=""/>', "missing-field"),
    ('<Id value="Example"/>', '<Id value="My Mod"/>', "id-with-spaces"),
    ('"v1.2.3"', '"1.2.3"', "bad-version"),
    ('"v1.2.3"', '"v1.2"', "bad-version"),
    ('"v1.2.*"', '"latest"', "bad-version"),
    ('<MultiplayerModule value="true"/>', '<MultiplayerModule value="yes"/>', "bad-boolean"),
    ('Id="Native"', 'Id="Example"', "self-dependency"),
    ('Id="Native"', "", "missing-field"),
    ('"Example.dll"', '"Example"', "bad-dll-name"),
    ('"Example.SubModule"', '"SubModule"', "no-namespace"),
    ('path="items"', 'path="itmes"', "missing-xml"),
    ("</Module>", "", "invalid-xml"),
])
def test_mistakes_are_found(module, old, new, code):
    edit(module, old, new)
    assert codes(module) == [code]


def test_duplicate_dependency(module):
    line = '<DependedModule Id="Native" DependentVersion="v1.2.*"/>'
    edit(module, line, line + line)
    assert codes(module) == ["duplicate-dependency"]


def test_build_placeholders_are_accepted(module):
    edit(module, '"v1.2.3"', '"v$version$"')
    assert codes(module, expected_version="v9.9.9") == []


def test_version_mismatch_with_a_tag(module):
    assert codes(module, expected_version="v1.2.4") == ["version-mismatch"]


def test_binaries(module):
    assert codes(module, require_binaries=True) == ["missing-dll"]
    folder = module / "bin/Win64_Shipping_Client"
    folder.mkdir(parents=True)
    (folder / "Example.dll").touch()
    assert codes(module, require_binaries=True) == []
    (folder / "TaleWorlds.Core.dll").touch()
    assert codes(module) == ["bundled-game-file"]


@pytest.mark.parametrize("name", ["items.xslt", "items/a.xml"])
def test_xslt_and_folders_satisfy_declared_xml(module, name):
    (module / "ModuleData/items.xml").unlink()
    target = module / "ModuleData" / name
    target.parent.mkdir(exist_ok=True)
    target.write_text("<Items/>")
    assert codes(module) == []


def test_broken_data_file_reports_its_line(module):
    (module / "ModuleData/items.xml").write_text("<Items>\n  <Item>\n</Items>")
    finding, = check.ModuleChecker(module / "SubModule.xml").run()
    assert (finding.code, finding.line) == ("invalid-xml", 3)
    assert finding.file.endswith("ModuleData/items.xml")


def test_entity_declarations_are_rejected(module):
    (module / "ModuleData/items.xml").write_text('<!DOCTYPE a [<!ENTITY x "y">]><a>&x;</a>')
    assert codes(module) == ["invalid-xml"]


def test_command_line(module, capsys):
    root = str(module.parent)
    assert check.main([root]) == 0
    assert check.main([root, "--expect-version", "v2.0.0", "--format", "github"]) == 1
    assert "::error file=" in capsys.readouterr().out
    assert check.main([root, "--expect-version", "v2.0.0", "--format", "json"]) == 1
    assert json.loads(capsys.readouterr().out)[0]["code"] == "version-mismatch"


def test_strict_turns_warnings_into_errors(module):
    edit(module, '"Example.SubModule"', '"SubModule"')
    assert check.main([str(module)]) == 0
    assert check.main([str(module), "--strict"]) == 1


def test_a_folder_without_modules_is_an_error(tmp_path):
    with pytest.raises(SystemExit) as e:
        check.main([str(tmp_path)])
    assert e.value.code == 2

from collections import Counter
from fractions import Fraction
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import ZipFile


def load_inputs(workbook):
    with ZipFile(workbook) as archive:
        xml = lambda path: ET.fromstring(archive.read(path))
        shared = ["".join(node.itertext()) for node in xml("xl/sharedStrings.xml")]
        rels = {node.get("Id"): node.get("Target") for node in xml("xl/_rels/workbook.xml.rels")}
        sheets = {}
        for node in xml("xl/workbook.xml").findall(".//{*}sheet"):
            rel_id = node.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
            cells = {}
            for cell in xml(rels[rel_id].lstrip("/")).findall(".//{*}c"):
                value = cell.findtext("{*}v", "")
                if cell.get("t") == "s" and value:
                    value = shared[int(value)]
                cells[cell.get("r")] = value
            sheets[node.get("name")] = cells
    return sheets


def input_rows(sheet, last_column):
    row_ids = sorted(int(ref[1:]) for ref, value in sheet.items()
                     if re.fullmatch(r"A[0-9]+", ref) and int(ref[1:]) >= 3 and value)
    return {number: {column: sheet.get(f"{column}{number}", "") for column in "ABCDEFGHI"[:last_column]}
            for number in row_ids}


def pass_rate(scripts, role=None):
    outcomes = Counter(row["E"] or row["D"] or "待执行" for row in scripts.values()
                       if role is None or row["B"] == role)
    passed = outcomes["通过"] + outcomes["复测通过"]
    failed = outcomes["失败"] + outcomes["复测失败"]
    return Fraction(passed, passed + failed) if passed + failed else None


def defect_counts(defects):
    remaining = [row for row in defects.values() if row["C"] in {"开放", "修复待复测"}]
    return Counter((row["B"], row["C"]) for row in remaining), sum(
        row["B"] in {"P2", "P3"} and not (
            row["I"] == "是" and row["F"] and row["G"] and row["H"]
        ) for row in remaining
    )


def main():
    data = load_inputs(Path(__file__).with_name("UAT-Signoff.xlsx"))
    review = data["上线评审"]
    scripts = input_rows(data["脚本执行"], 7)
    defects = input_rows(data["遗留缺陷"], 9)
    roles = [row["A"] for row in input_rows(data["岗位签字"], 7).values()]
    assert len(roles) == 4 and len(set(roles)) == 4
    assert all(pass_rate(scripts, role) == 1 for role in roles)
    assert pass_rate(scripts) == Fraction(review["H11"]) == 1
    grouped, missing = defect_counts(defects)
    for number, level in enumerate(("P0", "P1", "P2", "P3"), 14):
        opened, retest = grouped[level, "开放"], grouped[level, "修复待复测"]
        assert (opened, retest, opened + retest) == (
            int(review[f"C{number}"]), int(review[f"D{number}"]), int(review[f"B{number}"])
        )
    assert grouped["P1", "开放"] == grouped["P1", "修复待复测"] == 0
    assert missing == int(review["I15"]) == 0
    print("Baseline: each role 100%, total 100%; P2 open 1; P3 awaiting retest 1; closed P1 excluded.")
    scripts[3]["D"] = "失败"
    assert pass_rate(scripts, roles[0]) == Fraction(1, 2)
    assert pass_rate(scripts) == Fraction(7, 8)
    assert pass_rate({}) is None
    print("Change script D3 to failed: first role 50%, total 87.5%; empty input has no rate.")
    defects[3]["I"] = "否"
    assert defect_counts(defects)[1] == 1
    defects[4]["H"] = ""
    assert defect_counts(defects)[1] == 2
    defects[4]["C"] = "开放"
    grouped, missing = defect_counts(defects)
    assert (grouped["P3", "开放"], grouped["P3", "修复待复测"], missing) == (1, 0, 2)
    print("P2 and P3 missing mitigation: counts 1 then 2; P3 moves from retest to open.")
    print("PASS: independent calculation from shipped workbook inputs, no spreadsheet application required.")


if __name__ == "__main__":
    main()

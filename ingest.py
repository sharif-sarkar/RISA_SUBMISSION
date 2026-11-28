"""Source workbook reader and deterministic cleaner for CampusFest 2025.
Uses Python's standard-library ZIP/XML readers so there is no Excel engine dependency.
It preserves the uploaded workbook values and only removes repeated stable IDs.
"""
from __future__ import annotations
import json, re, zipfile, xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}
BASE = Path(__file__).resolve().parent

def col_idx(ref: str) -> int:
    letters = re.match(r"([A-Z]+)", ref).group(1)
    n = 0
    for c in letters:
        n = n * 26 + ord(c) - 64
    return n - 1

def parse_xlsx(path: str | Path) -> dict[str, list[list[object]]]:
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        workbook = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        relmap = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels}
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for item in root.findall("m:si", NS):
                shared.append("".join(t.text or "" for t in item.findall(".//m:t", NS)))
        sheets = {}
        for sh in workbook.findall("m:sheets/m:sheet", NS):
            name = sh.attrib["name"]
            target = relmap[sh.attrib["{" + NS["r"] + "}id"]]
            sheet_path = target if target.startswith("xl/") else "xl/" + target
            root = ET.fromstring(z.read(sheet_path))
            rows = []
            for row in root.findall(".//m:sheetData/m:row", NS):
                vals = []
                for cell in row.findall("m:c", NS):
                    idx = col_idx(cell.attrib["r"])
                    while len(vals) <= idx:
                        vals.append(None)
                    typ = cell.attrib.get("t")
                    value = cell.find("m:v", NS)
                    if typ == "inlineStr":
                        x = "".join(t.text or "" for t in cell.findall(".//m:t", NS))
                    elif value is None:
                        x = None
                    elif typ == "s":
                        x = shared[int(value.text)]
                    elif typ == "b":
                        x = value.text == "1"
                    else:
                        raw = value.text
                        try:
                            num = float(raw)
                            x = int(num) if num.is_integer() else num
                        except (TypeError, ValueError):
                            x = raw
                    vals[idx] = x
                if any(v is not None for v in vals):
                    rows.append(vals)
            headers = rows[0] if rows else []
            dict_rows = [dict(zip(headers, row)) for row in rows[1:]]
            sheets[name] = [r for r in dict_rows if any(v is not None for v in r.values())]
        return sheets

def excel_date(value: object) -> object:
    if isinstance(value, (int, float)) and value > 20000:
        dt = datetime(1899, 12, 30) + timedelta(days=float(value))
        if abs(float(value) - int(float(value))) < 1e-9:
            return dt.date().isoformat()
        return dt.isoformat(timespec="seconds")
    return value

def normalize_rows(rows: list[dict], date_fields: set[str]) -> list[dict]:
    out = []
    for row in rows:
        out.append({k: excel_date(v) if k in date_fields else v for k, v in row.items()})
    return out

def dedupe_exact(rows: list[dict], stable_id: str) -> tuple[list[dict], int]:
    seen = {}
    for row in rows:
        key = row.get(stable_id)
        if key is None:
            raise ValueError(f"Missing {stable_id} in row: {row}")
        if key in seen and seen[key] != row:
            raise ValueError(f"Conflicting repeated {stable_id}={key}; refusing silent overwrite")
        seen[key] = row
    return list(seen.values()), len(rows) - len(seen)

def main(attendee_path: str, sponsor_path: str):
    a = parse_xlsx(attendee_path)
    s = parse_xlsx(sponsor_path)
    date_fields = {
        "history_start", "history_end", "event_starts_at", "event_ends_at", "effective_at",
        "created_at", "planned_start_at", "planned_end_at", "activity_date", "first_seen_at",
        "occurred_at", "registered_at", "linked_at"
    }
    table_map = {
        "events": ("Event", None),
        "targets": ("Targets", None),
        "campaigns": ("Campaigns", None),
        "daily_marketing": ("Daily Marketing", "activity_id"),
        "people": ("People", None),
        "interactions": ("Interest and Engagement", "interaction_id"),
        "registrations": ("Registrations", "registration_id"),
        "registration_history": ("Registration History", "history_id"),
        "checkins": ("Check-ins", "event_id"),
    }
    cleaned = {}
    dedupe_counts = {}
    for out_name, (sheet_name, stable_id) in table_map.items():
        rows = normalize_rows(a[sheet_name], date_fields)
        if stable_id:
            rows, removed = dedupe_exact(rows, stable_id)
            dedupe_counts[out_name] = removed
        else:
            dedupe_counts[out_name] = 0
        cleaned[out_name] = rows
    activations = normalize_rows(s["Sponsor activations"], date_fields)
    # The sponsor workbook is intentionally restricted to the three activation links.
    assert len(activations) == 3, f"Expected 3 activation links, got {len(activations)}"
    (BASE / "data" / "attendee_2025_clean.json").write_text(
        json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (BASE / "data" / "sponsor_activations.json").write_text(
        json.dumps(activations, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    summary = {
        "source": "Attendee Dataset.xlsx",
        "event": cleaned["events"][0],
        "source_rows_cleaned": {k: len(v) for k, v in cleaned.items()},
        "duplicate_rows_removed": dedupe_counts,
        "sponsor_activations_included": len(activations),
        "attribution_definition": "People.first_campaign_id (first touch)",
        "reach_caveat": "reported_reach and impressions are platform-level, non-unique counts",
    }
    (BASE / "data" / "ingestion_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))

if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--attendee", required=True)
    p.add_argument("--sponsor", required=True)
    args = p.parse_args()
    main(args.attendee, args.sponsor)

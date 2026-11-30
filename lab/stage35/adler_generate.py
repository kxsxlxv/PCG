"""Export Adler cases using the Stage 35 planner and batch Blender compiler."""
import argparse
import json
from pathlib import Path
import subprocess

from plan_export import export_plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cases",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("blender",type=Path)
    parser.add_argument("--only",action="append")
    parser.add_argument("--use",choices=("house","apartments","hotel","garage","retail","office"))
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    rows = json.loads(args.cases.read_text(encoding="utf-8"))
    if args.only:
        rows = [row for row in rows if row["archetype"] in args.only]
    if args.use:
        rows=[row for row in rows if row["use"]==args.use]
    if not rows:raise ValueError("No matching cases")
    counts = {}
    errors = {}
    for row in rows:
        name = row["archetype"]
        counts[name] = counts.get(name,0)+1
        output = args.output / f"{name}-{counts[name]:02d}"
        output.mkdir(exist_ok=True)
        try:
            plan = export_plan(row)
        except (ValueError,RuntimeError) as exc:
            errors[row["building_id"]] = str(exc)
            continue
        (output/"plan.json").write_text(json.dumps(plan,allow_nan=False),encoding="utf-8")
    (args.output/"plan-errors.json").write_text(json.dumps(errors,indent=1),encoding="utf-8")
    script = Path(__file__).with_name("adler_blender.py")
    subprocess.run([str(args.blender),"-b","--factory-startup","--python-exit-code","2",
                    "-P",str(script),"--",str(args.output.resolve())],check=True,timeout=300)
    if errors:
        raise RuntimeError(f"Planning failed for {errors}")


if __name__ == "__main__":
    main()

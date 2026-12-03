"""Fail closed on lane changes outside its owned path prefixes."""
import argparse
import subprocess
import sys

LANES = {"modern-residential", "hotels", "retail", "offices", "garages", "glazing", "industrial-power", "kiosks"}

def git(*args):
    return subprocess.check_output(["git", *args])

def allowed(repo, slug):
    module = slug.replace("-", "_")
    if repo == "PCG":
        return (
            f"src/pcg/archetype_lanes/{module}/",
            f"lab/stage35/archetype_lanes/{module}/",
            f"tests/unit/archetype_lanes/{module}/",
            f"reports/archetypes/{slug}/",
        ), ()
    return (
        f"automation/archetypes/{slug}/",
        f"materials/archetypes/{slug}/",
        f"docs/archetypes/results/{slug}/",
    ), (f"ci/archetypes/{slug}/request.json",)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", choices=("PCG", "RealCityPCG_Unigine"), required=True)
    parser.add_argument("--slug", choices=sorted(LANES), required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", default="HEAD")
    args = parser.parse_args()
    base = git("merge-base", args.base, args.head).decode().strip()
    if not base:
        raise RuntimeError("No merge base; do not bypass ownership gate")
    prefixes, exact = allowed(args.repo, args.slug)
    paths = git("diff", "--name-only", "--no-renames", "-z", base, args.head).decode("utf-8").split("\0")
    paths = [path for path in paths if path]
    bad = [path for path in paths if path not in exact and not any(path.startswith(prefix) for prefix in prefixes)]
    print(f"OWNERSHIP lane={args.slug} base={base} changed={len(paths)}")
    for path in bad:
        print("SHARED_OR_FOREIGN_PATH", path)
    if bad:
        sys.exit("Coordinator must publish shared changes on integration before lane use.")
    print("OWNERSHIP_PASS")

if __name__ == "__main__":
    main()

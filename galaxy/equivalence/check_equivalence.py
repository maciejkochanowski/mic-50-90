#!/usr/bin/env python3
"""Check that the MIC-50-90 Galaxy tools give the same results as the command line.

The script runs eight analyses from the article and its appendices on a public
Galaxy server. For every job it downloads the outputs and the inputs exactly as
Galaxy stored them, runs the command that Galaxy recorded for the job in the
container image that Galaxy uses, and compares the two sets of files after
removing the recorded run times. A negative control then changes one reported
count by one isolate and confirms that the comparison detects it.

Example:
    python check_equivalence.py --server https://usegalaxy.org --runner docker

Without --api-key the analyses run in an anonymous Galaxy session, which
usegalaxy.org and usegalaxy.org.au allow; other servers need an API key.
With --history the script checks the jobs of an existing history, such as a
published one, instead of running new ones; no account is needed for that.
"""

import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parents[2]
APPENDIX = REPO / "examples" / "appendix" / "inputs"
TEST_DATA = REPO / "galaxy" / "tools" / "mic_50_90" / "test-data"
IMAGE = "quay.io/biocontainers/mic-50-90:2.0.0--pyhdfd78af_1"
TOOL = "toolshed.g2.bx.psu.edu/repos/iuc/{0}/{0}/2.0.0+galaxy0"

# Vector instructions used by numpy and OpenBLAS inside the container. The
# floating-point optimisation behind the maximum-entropy scenario of the
# laboratory report depends on them in the last digit; "avx2" matches the
# public Galaxy servers, "native" uses whatever the processor offers.
VECTOR_LEVELS = {
    "avx2": {
        "NPY_DISABLE_CPU_FEATURES": "AVX512F AVX512CD AVX512_SKX AVX512_CLX AVX512_CNL AVX512_ICL AVX512_SPR X86_V4",
        "OPENBLAS_CORETYPE": "Haswell",
    },
    "native": {},
}

# Galaxy output name -> file written by the program in out/
OUTPUT_FILES = {
    "distribution_table": "distribution.csv",
    "decisions": "decisions.csv",
    "results": "results.json",
    "configuration": "configuration.json",
    "report": "report.html",
    "reporting_counts": "reporting_counts.csv",
    "certificate": "reporting_certificates.json",
    "results_table": "results.csv",
    "table": "verification.csv",
    "summary": "verification.txt",
}

# The only values allowed to differ: how long each run took.
RUN_TIME_KEYS = {"runtime_seconds", "elapsed_seconds", "baseline_seconds",
                 "refinement_seconds", "generator_seconds", "receiver_seconds"}
RUN_TIME_TEXT = re.compile(r"(calculation time|search time|Runtime):? [0-9.]+ ?(s|seconds)")


def distribution(name, **params):
    return {"source|type": "json", "source|distribution": ("json", APPENDIX / name), **params}


CASES = [
    ("ampicillin", "mic_50_90_distribution", distribution("ampicillin-67-with-count-category.json")),
    ("ampicillin-population", "mic_50_90_distribution",
     distribution("ampicillin-67-with-count-conditional-population.json", **{"population|method": "range-calibrated"})),
    ("chloramphenicol", "mic_50_90_distribution", distribution("chloramphenicol-67-censored.json")),
    ("penicillin-7133", "mic_50_90_distribution", distribution("penicillin-7133-two-counts.json")),
    ("penicillin-precision", "mic_50_90_distribution",
     distribution("penicillin-2018-precision-after.json", **{"population|method": "range-calibrated", "precision_pp": "10"})),
    ("csv-with-questions", "mic_50_90_distribution", {
        "source|type": "csv",
        "source|summaries": ("csv", TEST_DATA / "csv-summaries.csv"),
        "source|panels": ("csv", TEST_DATA / "csv-panels.csv"),
        "targets": ("csv", TEST_DATA / "csv-targets.csv")}),
    ("laboratory-report", "mic_50_90_reporting", {
        "counts": ("csv", APPENDIX / "laboratory" / "counts.csv"),
        "panels": ("csv", APPENDIX / "laboratory" / "panels.csv"),
        "targets": ("csv", APPENDIX / "laboratory" / "targets.csv")}),
    # the certificate written by the laboratory report job is checked by the third tool
    ("check-received-report", "mic_50_90_verify_report", {"certificate": ("output", "laboratory-report", "certificate")}),
]
NEGATIVE_CONTROL_CASE = "ampicillin"


class Galaxy:
    def __init__(self, server, api_key=None, history=None):
        self.base = server.rstrip("/")
        self.s = requests.Session()
        if history:
            if api_key:
                self.s.headers["x-api-key"] = api_key
            self.history = history
        elif api_key:
            self.s.headers["x-api-key"] = api_key
            self.history = self.post("/api/histories", {"name": "MIC-50-90 2.0.0: Galaxy and command line"})["id"]
        else:
            if self.get("/api/configuration").get("require_login"):
                sys.exit(f"{self.base} asks for an account; pass --api-key or set GALAXY_API_KEY")
            self.history = self.get("/history/current_history_json")["id"]

    def get(self, path, **params):
        r = self.s.get(self.base + path, params=params, timeout=300)
        r.raise_for_status()
        return r.json()

    def post(self, path, payload):
        r = self.s.post(self.base + path, json=payload, timeout=300)
        if r.status_code >= 400:
            raise RuntimeError(f"{path}: {r.status_code} {r.text[:300]}")
        return r.json()

    def raw(self, dataset_id):
        r = self.s.get(f"{self.base}/api/datasets/{dataset_id}/display", timeout=300)
        r.raise_for_status()
        return r.content

    def upload(self, path, ext):
        out = self.post("/api/tools/fetch", {"history_id": self.history, "targets": [{
            "destination": {"type": "hdas"},
            "elements": [{"src": "pasted", "paste_content": Path(path).read_text(), "name": Path(path).name, "ext": ext}]}]})
        return out["outputs"][0]["id"]

    def wait(self, dataset_id, limit=3600):
        t0 = time.time()
        while time.time() - t0 < limit:
            state = self.get(f"/api/datasets/{dataset_id}")["state"]
            if state in ("ok", "error", "failed_metadata", "discarded", "deferred"):
                return state
            time.sleep(5)
        return "timeout"


def normalise(name, data):
    """Remove the recorded run times; everything else is compared byte for byte."""
    if name.endswith(".json"):
        def clear(o):
            if isinstance(o, dict):
                return {k: (None if k in RUN_TIME_KEYS else clear(v)) for k, v in o.items()}
            if isinstance(o, list):
                return [clear(v) for v in o]
            return o
        return json.dumps(clear(json.loads(data)), sort_keys=True).encode()
    if name.endswith(".csv"):
        rows = list(csv.reader(io.StringIO(data.decode())))
        cols = [i for i, h in enumerate(rows[0] if rows else []) if h in RUN_TIME_KEYS]
        for row in rows[1:]:
            for i in cols:
                if i < len(row):
                    row[i] = ""
        buf = io.StringIO()
        csv.writer(buf, lineterminator="\n").writerows(rows)
        return buf.getvalue().encode()
    if name.endswith(".html"):
        return RUN_TIME_TEXT.sub(r"\1: -", data.decode()).encode()
    return data


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def container_command(args, workdir, argv):
    env = VECTOR_LEVELS[args.vector_level]
    if args.runner == "docker":
        e = [x for k, v in env.items() for x in ("-e", f"{k}={v}")]
        return ["docker", "run", "--rm", "-v", f"{workdir}:/data", "-w", "/data", *e, args.image, *argv]
    if args.runner == "apptainer":
        e = [x for k, v in env.items() for x in ("--env", f"{k}={v}")]
        return ["apptainer", "exec", "--cleanenv", "--bind", f"{workdir}:/data", "--pwd", "/data", *e,
                f"docker://{args.image}", *argv]
    # chroot into an unpacked copy of the image (needs root); workdir lies inside it
    inside = "/" + str(Path(workdir).relative_to(args.rootfs))
    e = [f"{k}={v}" for k, v in env.items()]
    return ["chroot", str(args.rootfs), "/usr/bin/env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", *e,
            "/bin/sh", "-c", 'cd "$0" && exec "$@"', inside, *argv]


def rerun(args, job, stored_inputs, tmp, label, edit=None):
    """Run the program command that Galaxy recorded for the job, on the inputs Galaxy stored."""
    workdir = Path(tempfile.mkdtemp(prefix=label + "-", dir=tmp))
    argv = None
    for part in (p.strip() for p in job["command_line"].split("&&")):
        words = shlex.split(part)
        if words[:2] == ["ln", "-s"]:
            uuid = re.search(r"dataset_([0-9a-f-]+)\.dat", words[2]).group(1)
            shutil.copy(stored_inputs[uuid], workdir / words[3])
        elif words and words[0] == "mic-50-90":
            argv = words
    if argv is None:
        raise RuntimeError(f"no mic-50-90 command in job {job['id']}")
    for i, w in enumerate(argv):
        m = re.search(r"dataset_([0-9a-f-]+)\.dat", w)
        if m:
            shutil.copy(stored_inputs[m.group(1)], workdir / f"input-{i}")
            argv[i] = f"input-{i}"
    if edit:
        edit(workdir)
    r = subprocess.run(container_command(args, workdir, argv), capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{label}: command line exited with {r.returncode}: {r.stderr[-500:]}")
    return workdir / "out"


def compare(galaxy_files, out_dir):
    rows = []
    for name, data in galaxy_files.items():
        local = OUTPUT_FILES[name]
        cli = (out_dir / local).read_bytes()
        rows.append({"output": name, "file": local, "galaxy_sha256": sha256(data), "cli_sha256": sha256(cli),
                     "identical_bytes": data == cli,
                     "identical_without_run_times": normalise(local, data) == normalise(local, cli)})
    return rows


def lower_one_count(workdir):
    path = workdir / "input.json"
    data = json.loads(path.read_text())
    data["additional_counts"][0]["count"] -= 1
    path.write_text(json.dumps(data, indent=2))


def run_cases(gx):
    """Run the eight analyses in a new history and return their jobs, outputs and stored inputs."""
    uploads, jobs, results, stored = {}, {}, {}, {}
    for case, tool, params in CASES:
        inputs = {}
        for key, value in params.items():
            if isinstance(value, tuple) and value[0] == "output":
                inputs[key] = {"src": "hda", "id": results[value[1]][value[2]]}
            elif isinstance(value, tuple):
                if value[1] not in uploads:
                    uploads[value[1]] = gx.upload(value[1], value[0])
                    gx.wait(uploads[value[1]])
                inputs[key] = {"src": "hda", "id": uploads[value[1]]}
            else:
                inputs[key] = value
        run = gx.post("/api/tools", {"history_id": gx.history, "tool_id": TOOL.format(tool), "inputs": inputs})
        outputs = {o["output_name"]: o["id"] for o in run["outputs"]}
        states = {name: gx.wait(i) for name, i in outputs.items()}
        job = gx.get(f"/api/jobs/{run['jobs'][0]['id']}", full="true")
        print(f"{case}: Galaxy job {job['state']}, {job['tool_id'].split('/')[-2]} {job['tool_id'].split('/')[-1]}", flush=True)
        if job["state"] != "ok" or any(s != "ok" for s in states.values()):
            sys.exit(f"{case}: Galaxy job did not finish: {states}")
        results[case], jobs[case] = outputs, job
        for value in job["inputs"].values():
            meta = gx.get(f"/api/datasets/{value['id']}")
            stored[meta["uuid"].replace("-", "")] = stored[meta["uuid"]] = gx.raw(value["id"])
    return jobs, results, stored


def jobs_in_history(gx):
    """Find the eight analyses in an existing history and return their jobs, outputs and stored inputs."""
    main_input = {}
    for case, tool, params in CASES:
        names = [Path(v[1]).name for k, v in params.items() if k in ("source|distribution", "source|summaries")]
        main_input[(tool, names[0] if names else None)] = case
    jobs, results, stored, seen = {}, {}, {}, set()
    for item in gx.get(f"/api/histories/{gx.history}/contents", v="dev", keys="id,deleted"):
        if item["deleted"]:
            continue
        job_id = gx.get(f"/api/datasets/{item['id']}", keys="creating_job")["creating_job"]
        if job_id in seen:
            continue
        seen.add(job_id)
        job = gx.get(f"/api/jobs/{job_id}", full="true")
        tool = job["tool_id"].split("/")[-2] if "/" in job["tool_id"] else job["tool_id"]
        if not tool.startswith("mic_50_90"):
            continue
        metas = [gx.get(f"/api/datasets/{v['id']}") for v in job["inputs"].values()]
        names = [m["name"].split("/")[-1] for m in metas]
        case = main_input.get((tool, None)) or next((main_input[(tool, n)] for n in names if (tool, n) in main_input), None)
        if case is None or case in jobs:
            continue
        print(f"{case}: Galaxy job {job['state']}, {tool} {job['tool_id'].split('/')[-1]}", flush=True)
        if job["state"] != "ok":
            sys.exit(f"{case}: Galaxy job did not finish: {job['state']}")
        jobs[case], results[case] = job, {name: o["id"] for name, o in job["outputs"].items()}
        for value, meta in zip(job["inputs"].values(), metas):
            stored[meta["uuid"].replace("-", "")] = stored[meta["uuid"]] = gx.raw(value["id"])
    missing = [case for case, _, _ in CASES if case not in jobs]
    if missing:
        sys.exit(f"history {gx.history} lacks: {', '.join(missing)}")
    return jobs, results, stored


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--server", default="https://usegalaxy.org")
    ap.add_argument("--api-key", default=os.environ.get("GALAXY_API_KEY"))
    ap.add_argument("--runner", choices=["docker", "apptainer", "chroot"], default="docker")
    ap.add_argument("--rootfs", type=Path, help="unpacked copy of the image, for --runner chroot")
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--vector-level", choices=sorted(VECTOR_LEVELS), default="avx2")
    ap.add_argument("--history", help="check the jobs of an existing history, such as a published one, instead of running them")
    ap.add_argument("--out", type=Path, help="CSV file for the comparison table")
    args = ap.parse_args()
    if args.runner == "chroot" and not args.rootfs:
        ap.error("--runner chroot needs --rootfs")

    host = re.sub(r"^https?://", "", args.server.rstrip("/"))
    gx = Galaxy(args.server, args.api_key, args.history)
    if args.history:
        jobs, results, stored = jobs_in_history(gx)
    else:
        jobs, results, stored = run_cases(gx)

    table = []
    with tempfile.TemporaryDirectory(dir=args.rootfs if args.runner == "chroot" else None) as tmp:
        files = {}
        for uuid, data in stored.items():
            p = Path(tmp) / f"stored-{uuid}"
            p.write_bytes(data)
            files[uuid] = p
        for case, _, _ in CASES:
            out = rerun(args, jobs[case], files, tmp, case)
            galaxy_files = {name: gx.raw(i) for name, i in results[case].items()}
            for row in compare(galaxy_files, out):
                table.append({"case": case, "tool": jobs[case]["tool_id"].split("/")[-2], **row})
        control = rerun(args, jobs[NEGATIVE_CONTROL_CASE], files, tmp, "negative-control", edit=lower_one_count)
        galaxy_files = {name: gx.raw(i) for name, i in results[NEGATIVE_CONTROL_CASE].items()}
        control_rows = compare(galaxy_files, control)
    detected = any(not r["identical_without_run_times"] for r in control_rows)

    same = sum(r["identical_without_run_times"] for r in table)
    exact = sum(r["identical_bytes"] for r in table)
    print(f"\n{host}: {same} of {len(table)} output files identical after removing run times "
          f"({exact} identical byte for byte); negative control {'detected' if detected else 'NOT detected'}")
    for r in table:
        if not r["identical_without_run_times"]:
            print(f"  different: {r['case']} {r['file']}")

    out_path = args.out or Path(__file__).with_name("results") / f"{'history-' if args.history else ''}{host}.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.date.today().isoformat()
    with open(out_path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["server", "date", "image", "vector_level", "case", "tool", "output", "file",
                                           "galaxy_sha256", "cli_sha256", "identical_bytes", "identical_without_run_times"],
                           lineterminator="\n")
        w.writeheader()
        for r in table:
            w.writerow({"server": host, "date": stamp, "image": args.image, "vector_level": args.vector_level, **r})
        w.writerow({"server": host, "date": stamp, "image": args.image, "vector_level": args.vector_level,
                    "case": "negative-control", "tool": "mic_50_90_distribution",
                    "output": "one reported count lowered by one isolate", "file": "",
                    "galaxy_sha256": "", "cli_sha256": "", "identical_bytes": "",
                    "identical_without_run_times": "difference detected" if detected else "NOT detected"})
    print(f"table written to {out_path}")
    return 0 if same == len(table) and detected else 1


if __name__ == "__main__":
    sys.exit(main())

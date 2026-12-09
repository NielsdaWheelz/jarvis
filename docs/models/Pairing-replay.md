# replay the pairing model

run from this directory with python 3, java and the tla2tools 1.7.4 jar. set `JAVA` to the jvm executable when it is outside your path. the sample cfg supplies the common safety invariants. red cases remove one guard. witness cases check a deliberately false assertion so tlc prints a trace reaching the requested state. positive cases explore every reachable state of their finite configuration.

```sh
python3 - /path/to/tla2tools.jar <<'PY'
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

jar = Path(sys.argv[1]).resolve(strict=True)
module = Path("Pairing.tla").resolve(strict=True)
template = Path("Pairing.cfg").read_text()
# name, source history, workers, allow parking, serial arrivals, check settling,
# disabled guard, expected invariant violation (None means green).
cases = [
    ("race", "race", 2, True, False, True, None, None),
    ("reserved", "reserved", 2, True, False, True, None, None),
    ("eight", "eight", 1, False, True, True, None, None),
    ("reverse", "reverse", 1, False, True, True, None, None),
    ("cross", "cross", 2, False, False, False, None, None),
    ("continue", "continue", 1, False, True, True, None, None),
    ("broken-commit", "race", 2, True, False, False, "BadCommit", "SingleParent"),
    ("broken-receipt", "four-jarvis", 2, True, False, False, "BadReceipt", "OnlyIssued"),
    ("broken-priority", "cross", 2, False, False, False, "BadPriority", "Priority"),
    ("priority-witness", "cross", 2, False, False, False, None, "NoBlockedChoice"),
    ("eight-witness", "eight", 1, False, True, False, None, "NoEight"),
    ("cross-witness", "cross", 2, False, False, False, None, "NoMixedFour"),
    ("continue-witness", "continue", 1, False, True, False, None, "NoEight"),
]
for name, history, workers, parks, serial, settles, disabled, expected in cases:
    cfg = template.partition("PROPERTY Settles")[0].rstrip() + "\n"
    settings = dict(Scenario='"' + history + '"', Workers=str(workers),
                    Faults=str(parks).upper(), SerialInputs=str(serial).upper())
    if disabled:
        settings[disabled] = "TRUE"
    for key, value in settings.items():
        cfg, count = re.subn(rf"(?m)^(    {key} = ).+$", rf"\g<1>{value}", cfg)
        assert count == 1, key
    if expected and not disabled:
        cfg += "    " + expected + "\n"
    if settles:
        cfg += "PROPERTY Settles\n"
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd / "Pairing.tla").write_bytes(module.read_bytes())
        (wd / "case.cfg").write_text(cfg)
        args = [os.environ.get("JAVA","java"), "-Djava.io.tmpdir=" + tmp,
                "-Xmx768m", "-XX:+UseParallelGC", "-cp", str(jar), "tlc2.TLC",
                "-workers", "1", "-deadlock", "-seed", "1", "-fp", "0",
                "-metadir", str(wd / "states"), "-config", "case.cfg", "Pairing.tla"]
        run = subprocess.run(args, cwd=wd, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
    output = run.stdout
    if expected:
        passed = run.returncode != 0 and f"Invariant {expected} is violated" in output
    else:
        passed = run.returncode == 0 and "No error has been found" in output
    if not passed:
        raise SystemExit(name + "\n" + output)
    states = re.findall(r"([\d,]+) distinct states found", output)[-1]
    print(name, states, expected or "pass")
PY
```

`-deadlock` allows terminal stuttering. five positive configurations check conditional settling. the cross case checks safety while two workers compete. the model abstracts a successful search as any returned subset of eligible ids. wakeup wiring, lease expiry, provider output, ranking quality and the 400 ms bound require the live integration checks in the [plan](../subject-memory-pairing.md).

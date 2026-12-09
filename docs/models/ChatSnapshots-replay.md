# replay the whole-chat snapshot model

run from this directory with python 3, java and tla2tools 1.7.4. set JAVA to the jvm path when needed. the older pairing model still covers fixed part slots and shared-stream issued choices. its cross-chat fragment cases belong to the held candidate.

```sh
python3 - /path/to/tla2tools.jar <<'PY'
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

jar = Path(sys.argv[1]).resolve(strict=True)
module = Path("ChatSnapshots.tla").resolve(strict=True)
base = Path("ChatSnapshots.cfg").read_text()
cases = [
    ("race", "race", None, None),
    ("wide", "wide", None, None),
    ("missing-binding", "race", "BadBinding", "OneChatInBriefing"),
    ("live-zoom", "wide", "BadZoom", "FrozenZoom"),
    ("stale-upper", "race", "BadUpperCommit", "SingleUpperParent"),
    ("frozen-after-append", "wide", None, "NoFrozenWidePairAfterAppend"),
    ("four-chats", "race", None, "NoFourChats"),
]
with TemporaryDirectory() as scratch:
    for name, scenario, mutation, violation in cases:
        cfg = base.replace('Scenario = "race"', f'Scenario = "{scenario}"')
        if mutation:
            cfg = cfg.replace(f"{mutation} = FALSE", f"{mutation} = TRUE")
        elif violation:
            cfg = cfg.replace("CHECK_DEADLOCK FALSE", f"    {violation}\nCHECK_DEADLOCK FALSE")
        home = Path(scratch) / name
        home.mkdir()
        (home / "check.cfg").write_text(cfg)
        (home / module.name).write_bytes(module.read_bytes())
        run = subprocess.run(
            [os.environ.get("JAVA", "java"), "-jar", str(jar), "-workers", "2",
             "-cleanup", "-metadir", "states", "-config", "check.cfg", module.name],
            cwd=home,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        if violation:
            assert run.returncode != 0 and f"Invariant {violation} is violated" in run.stdout, run.stdout
        else:
            assert run.returncode == 0 and "No error has been found" in run.stdout, run.stdout
        count = re.search(r"(\d+) distinct states found", run.stdout)
        assert count, run.stdout
        print(name, count[1], violation or "pass")
PY
```

the race explores append, competing model proposals for the same chat and higher binary joins. the wide case checks a five-part chat and a twenty-part chat. the three invalid variants must fail. the witnesses require the model to reach a frozen 25-part pair after append and an upper group covering four separate chats. the finite model assumes local material is ready. it stages upper proposals before atomic publication, including concurrent proposals with identical children. the local partition assertion checks block arithmetic. local publication and isolation from semantic pairing are runtime acceptance tests. its coverage check splits grouped prefixes and local suffixes before applying the briefing byte limit. real postgres checks must exercise work leases, local publication revisions, grants, live inference and timing.

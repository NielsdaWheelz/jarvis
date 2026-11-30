# repository simplification

at `1085a37`, jarvis has 75,980 first-party lines. the requested ceiling is 15,196, a reduction of 60,784. the feasibility of conserving the product at that size is open. count all tracked physical text lines, including blanks, comments, tests and deployment code. the whole checkout contains 91,799 text lines. documentation accounts for 9,784, dependency locks for 1,696, and third-party libraries, font materials and the gradle launcher for 4,339. seven binary files contribute no lines.

from the repository root, substitute the candidate commit to measure again.

```sh
git grep -I -h -e '' 1085a37 -- . ':!docs/**' ':!README.md' ':!uv.lock' \
  ':!src/jarvis/static/home/pdf/**' ':!src/jarvis/static/home/markdown-it-*/**' \
  ':!src/jarvis/static/home/fonts/**' ':!android/gradlew' ':!**/literata_ofl.txt' | wc -l
```

| baseline slice | lines | responsibility |
|---|---:|---|
| python package | 46,466 | google connectors and editors (13,840), event/work/tool modules and shared utilities (8,859), provider and agent integration (8,534), startup/config/schema (5,297), home api and device state (5,145), memory and capture (4,791). these are file-level allocations, including mixed-purpose modules. |
| deployment | 10,162 | install, upgrade, release, cutover, backup and restore |
| android | 8,281 | signed native client, device storage and app packaging |
| browser | 6,332 | home, conversation, file views and editors |
| migrations | 3,443 | schema transitions and retained identities |
| tests | 993 | antigravity and capture retry checks |
| configuration and scripts | 303 | project definition, tooling and verification |

the root readme defines the product contract. each event starts a turn with the same capabilities. the agent decides what to do. effects that send mail or change a calendar event involving another person require owner input. postgres holds product state. the provider runtime, agent kernel, tool library and universal memory library each own separate mechanisms. removing an adapter requires checking its entry point and its caller across that boundary.

## candidates and verification gaps

- the historical capture command requires a stopped schema `0020` snapshot. commit `85d137a` removed the release runner's archive rewrite call and advanced its source schema. the planner and rewriter occupy 1,111 lines. retirement must preserve migration `0021`, the retired-source addresses, and the ability to open surviving originals.
- `actions.py` (3,063 lines) handles durable execution, agent delegation, workspace receipts and retired worker settlement. check which historic contracts still have unresolved effects before removing a decoder. an uncertain result cannot authorize a second send. a cut needs an explicit transition model and recovery tests at the transaction boundary.
- the presence projection and android parser admit states with disputed producers. the existing presence issue identifies candidate edges. verify reachability against current pause, recovery and approval transitions before simplifying the wire. [presence issue](presence-unreachable-states.md)
- each sliced review must trace entity identity from origin through storage and return to the user. the repository-wide identity and invariant inventories, latency measurements and state-machine checks remain incomplete. close this issue when each slice has a verified contract, a measured before/after count and traceable outcomes, and the remaining code and size have been reconciled with the target.

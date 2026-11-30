# interrupted held generation retirement

if the mac restore process dies after replacing `held/current.json` and before removing its predecessor, both generations remain in the owner kit. a retry reads the new pointer and succeeds. its receipt names the selected generation alone, so the former generation continues to occupy local storage. the selection and offline reads still work.

on a disposable kit, terminate immediately after the pointer rename and retry the same generation. both the baseline and the revised promotion left the former three files on disk. their test payloads totaled 1,442,048 bytes. actual space depends on the archive and database sizes.

resolution requires identifying an authorized predecessor across interruption, verifying the selected copy, and reclaiming only that predecessor. exercise interruption before and after pointer publication with an unrelated generation present. the unrelated copy and the verified selection must survive.

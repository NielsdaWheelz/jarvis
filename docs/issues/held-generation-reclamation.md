# interrupted held generation retirement

if the mac restore process dies after replacing `held/current.json` and before removing its predecessor, both generations remain in the owner kit. a retry reads the new pointer and succeeds. its receipt names the selected generation alone, so the former generation continues to occupy local storage. the selection and offline reads still work.

on a disposable kit, terminate immediately after the pointer rename and retry the same generation. both the baseline and the revised promotion left the former three files on disk. their test payloads totaled 1,442,048 bytes. actual space depends on the archive and database sizes.

resolution requires identifying an authorized predecessor across interruption, verifying the selected copy, and reclaiming only that predecessor. exercise interruption before and after pointer publication with an unrelated generation present. the unrelated copy and the verified selection must survive.

a mac rehearsal rejected a list of generation ids as deletion authority. the new writer recorded the selected generation, then died before replacing the pointer. the original writer at `70c7ca8` promoted another generation and removed its predecessor. the owner copied the saved predecessor back under its original name and added a note. retrying the selected generation with the prototype removed the reimported directory and its note. the three backup files had the original hashes; the directory had a different inode. a separate unrelated generation survived.

the current restorer checks an existing incoming directory against the three verified payloads and can select an exact match in place. when the address is occupied by different bytes or other entries, move that directory aside intact before retrying the same remote generation. the old selection remains available.

a fresh selection on the kit's filevault-backed apfs volume records the local identities of its directory and files. the restore report names `preserved_held_path` when a previous selection was borrowed, recorded by an older release, stored on another filesystem, altered or reimported. inspect the named path before reclaiming space. a copy of the earlier reader and both encrypted files may remain. older restore executables retain their historical deletion behavior.

interruption after publishing the pointer can still leave all or part of the former generation. a retirement io error produces a failed report naming the usable held generation, the previous path and the retirement phase. the current receipt cannot authorize a later sweep. resolution requires independently proving the identity of the interrupted predecessor after rollback and reimport. a genuinely newer verified copy must still supersede a damaged selection.

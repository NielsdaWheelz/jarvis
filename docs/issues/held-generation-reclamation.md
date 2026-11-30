# interrupted held generation retirement

if the mac restore process dies after replacing `held/current.json` and before removing its predecessor, both generations remain in the owner kit. a retry reads the new pointer and succeeds. its receipt names the selected generation alone, so the former generation continues to occupy local storage. the selection and offline reads still work.

on a disposable kit, terminate immediately after the pointer rename and retry the same generation. both the baseline and the revised promotion left the former three files on disk. their test payloads totaled 1,442,048 bytes. actual space depends on the archive and database sizes.

resolution requires identifying an authorized predecessor across interruption, verifying the selected copy, and reclaiming only that predecessor. exercise interruption before and after pointer publication with an unrelated generation present. the unrelated copy and the verified selection must survive.

a mac rehearsal rejected a list of generation ids as deletion authority. the new writer recorded the selected generation, then died before replacing the pointer. the original writer at `70c7ca8` promoted another generation and removed its predecessor. the owner copied the saved predecessor back under its original name and added a note. retrying the selected generation with the prototype removed the reimported directory and its note. the three backup files had the original hashes; the directory had a different inode. a separate unrelated generation survived.

leave unselected directories in place when their provenance is unknown. any automatic fix must bind permission to the particular directory being retired, consume that permission across partial deletion and preserve reimported copies and owner files. exercise the rollback above and a second promotion after the selected copy is damaged. a newer verified remote generation must still be able to replace it.

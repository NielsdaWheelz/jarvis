# mac restore sometimes fails during postgres initialization

the strict reader can stop before opening a backup. it creates `/work/pgdata` on the filevault-backed mac bind mount, assigns it to postgres, then runs initdb as postgres. on november 29, initdb reported that this directory had the wrong owner. the same reader and dump can succeed on another fresh mount.

the original 0030 reader image `b5addf150920` reproduced the failure on the fourth isolated start with no dump mounted. the server's own initialization subprocess rejected the directory. the 0032 reader also reported a database-initialization failure during schema qualification. the underlying cause of the observed ownership mismatch is open. diagnostic output is retained in `~/.local/state/jarvis/verified-slices/bootstrap/reader-starts.json`.

reproduce with a disposable directory on the encrypted mac volume and the reader's existing directory creation, ownership assignment and initdb commands. resolve by establishing reliable postgres ownership while preserving the private plaintext storage boundary and generation-pinned reader behavior. verify both readers with real dumps after the fix. [restore workspace](../../deploy/memory_backup_restore.py) · [reader initialization](../../deploy/memory_reader.py)

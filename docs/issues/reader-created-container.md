# controller death between docker create and start

the recovery controller creates an auto-removing container, inspects its selected image and starts it. a controller killed after create and before start can leave that container in the created state. the program has not run. its mount declarations can continue referring to the restore workspace. handled failures remove the caller's container, and docker auto-removes a started container on exit.

a disposable mac rehearsal killed the controller after create and observed one container with state created and auto-remove true. inspect the exact `jarvis-memory-restore-<uuid>` container and its mounts, confirm its owning restore has ended, then remove that id with `docker rm --volumes <id>`. unrelated containers have independent ownership.

resolution requires recovering the exact never-started container after controller death while preserving concurrent qualification and older pinned reader entrypoints. repeat the kill with another active restore and check both owners.

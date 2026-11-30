# interrupted activation can leave an upload directory

the workstation creates a private directory under `/tmp/jarvis-qualification.*` on the deployment host. it sends the qualification and optional reader, mapping, client and historical drive inputs in separate scp calls. the final root command verifies the target release, copies the inputs into its own staging directory and removes the upload directory. a failed scp or release receipt check can exit before removal. disk usage and the lifetime of these files then depend on the host's temporary-file policy. [activation transport](../../deploy/activate-release)

at `24d1b3a`, both failures reproduced in a disposable linux target with generated inputs. neither launched activation. the private upload directory remained. the fixture used a 4 mib historical sidecar. installed residue and retention are unknown.

close when both failures release the exact upload or an established host policy bounds its lifetime. an interrupted controller must preserve any files needed by its detached activation. a workstation exit trap cannot issue cleanup when the connection is gone.

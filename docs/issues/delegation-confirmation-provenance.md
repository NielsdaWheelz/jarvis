# older worker confirmations can lack proof of the assignment

earlier observers recorded a worker submission as confirmed on a pending job lookup. a genuine matching submission can also confirm a job without a terminal. both histories have the same stored receipt. a still-open job left in that state at upgrade can attribute its answer to the wrong brief. occupancy is unknown.

skid v0.31.1 and v0.34.0 compare the request digest during submission and keep it private. their read-only result reports the answer digest. a matched read on the original release is needed to settle each outstanding assignment. a missing result can remain unknown.

the managed release checks the stopped action ledger before activation. it blocks older queued, executing or approval-pending delegation and any unacknowledged result. the original release owns settlement. the managed release retains settled public receipts and their scoped answer reads from the original ledger.

a private rehearsal used schema `0041` and the previous release's ledger writers. activation was blocked both before settlement and before acknowledgement. after acknowledgement the candidate read the retained receipts and paged the original answer within its causal component. it excluded the historical actions from replay and follow-ups and left the audited rows unchanged.

close when a stopped deployment check establishes that no older delegation remains outstanding, with the original receipts and sealed answers retained. live occupancy is still unknown.

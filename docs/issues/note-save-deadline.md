# note saves can overrun the deadline during dispatch

the pinned `llm-tools` executor samples `remaining_elapsed_seconds` before
awaiting `dispatch_started()` and starts its timer afterward. a slow database
claim adds its duration to the note deadline.

in the unix-socket fixture, delaying the claim by 250 ms and stalling the post
returned `unavailable` after 756 ms on a 500 ms budget. the pool was empty.

close when the executor honors the original absolute deadline through the claim
and handler. the same probe should finish near 500 ms, leave the write
recoverable and release the connection with one cancellation owner.

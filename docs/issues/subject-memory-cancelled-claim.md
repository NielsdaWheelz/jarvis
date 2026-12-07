# foreground cancellation leaves an unsent pairing job leased

the worker claims a job for six minutes before opening the provider route. foreground work can cancel it before dispatch. that return path leaves the claim untouched and the interrupted item remains unavailable until the lease expires.

reproduce by pausing route selection after the claim commits, then sending foreground work. resolve when the next idle cycle can reclaim the exact job after a confirmed pre-dispatch cancellation. keep the existing lease protection for crashes and uncertain submissions.

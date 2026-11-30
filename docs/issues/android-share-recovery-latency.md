# cold android share recovery

on the api 36 emulator, tapping a recents card after process death took
1,563, 1,832 and 2,069 ms until the recovery choices appeared in the active
accessibility tree. activitymanager reported a first display at 1,907 ms for
the last sample. with the choices already mounted, tapping “add to draft”
exposed the copying status in 66 ms with the source stream still blocked.
these are debug builds. handset latency and the first operating-system
animation frame were not measured.

one ordinary cold share took 3,440 ms from the sender's launch to the first
application draw. the process request followed the launch by 180 ms. process
creation took another 752 ms. activity creation began 833 ms later and took
229 ms. the first draw followed 1,446 ms after activity creation returned.
the samples establish a delay in presenting usable controls on this emulator.

in a fixture-signed release build with ahead-of-time compilation, the same
emulator exposed the choices 1,080 ms after the tap. activity creation began
at 643 ms and the app first drew at 807 ms. a trial using platform buttons
took 1,237 ms to expose the choices, with activity creation at 744 ms and
first draw at 993 ms. each renderer was sampled once.

reproduce by backgrounding a receiver with an open original, killing the
process and selecting its existing task. measure a signed build on the target handset
from the card tap to the first actionable controls. close when that interval
meets 400 ms and ordinary receiving still shows immediate copying feedback.

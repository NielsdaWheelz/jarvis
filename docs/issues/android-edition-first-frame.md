# android edition first-frame latency

a 140-edition work on the api-36 pixel-6 emulator took 1,000 ms in one shelf
expansion from the prepared api response to the animation callback after the
first edition row was laid out. twelve rows were composed. most repeats were
faster. that sample did not capture main-thread cpu or phase timings, so its
cause remains open.

a fresh-process four-row control took 764 ms. decoding took 1 ms, followed by 702 ms from
decode to layout (50 ms of main-thread cpu), and 61 ms to the next animation
callback. a 140-row control took 629 ms, including 536 ms from decode to
layout and 280 ms of main-thread cpu in that interval. these samples identify
where those waits occurred. they cannot identify the cause of the earlier
one-second sample.

expand a work with 140 editions published on one local day. compare with four
editions under the same conditions. capture response decoding, first layout
and the next frame on the target phone, including a cold entry and repeated
expansions. close when the delay is explained and the affected interaction
consistently shows its first rows within 400 ms.

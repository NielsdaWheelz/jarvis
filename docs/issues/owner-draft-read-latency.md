# opening a large owner draft exceeds 400 ms

an admitted 25,000,000-byte attachment produced a 34,211,111-byte mime message. on macbook, a fresh local gmail http response, mime inspection, database checks and the complete home response took 622 ms to inspect and 585 ms to open that file before the draft refactor. the revised path took 685 ms and 557 ms. each endpoint read the provider once. these are single samples with synthetic bytes on loopback. first client feedback and real google latency were not measured.

close when representative desktop and mobile browser measurements establish feedback within 400 ms and isolate the remaining time to the complete draft or file. any change must preserve exact draft version, both grant checks and original attachment bytes.

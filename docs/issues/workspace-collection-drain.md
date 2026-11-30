# large calendar pages require repeated provider reads

a local continuation rereads and fingerprints the full provider page before exposing the next window. a synthetic calendar listing with 250 descriptions of 7,800 bytes needed 50 provider reads to drain one page. the callbacks processed 12,500 rows and 97,982,750 cumulative provider bytes.

on macbook, seven candidate runs took 395–881 ms per complete listing. across 350 individual callbacks the median was 6.5 ms and the maximum was 266 ms. the fixture supplied decoded provider responses in memory. google latency and transfer time add to these measurements.

close when a large valid listing can be drained with less repeated provider work while preserving the specified freshness, omission and continuation behavior.

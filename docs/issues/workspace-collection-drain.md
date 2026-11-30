# large calendar pages require repeated provider reads

a local continuation rereads and fingerprints the full provider page before exposing the next window. before fitting the complete result frame, a synthetic calendar listing with 250 descriptions of 7,800 bytes needed 50 provider reads to drain one page. the callbacks processed 12,500 rows and 97,982,750 cumulative provider bytes.

on macbook, seven candidate runs took 395–881 ms per complete listing. across 350 individual callbacks the median was 6.5 ms and the maximum was 266 ms. the fixture supplied decoded provider responses in memory. google latency and transfer time add to these measurements.

the installed calendar binding and a loopback mcp peer reproduced the tradeoff. for 250 calendars with 7,800-byte descriptions, a five-row provider page cut resource response bytes from 97,887,050 to 1,959,632. both widths used 50 discovery and 50 listing calls. for 1,000 calendars with short descriptions, the existing width of 250 returned every calendar in four listing calls. five-row pages exhausted the 16 kib cursor after 182 calls and 910 calendars. the last 90 were unreachable.

the wider page detected an edit to a previously observed row when opening the next local window. five-row pages had already advanced to another provider token. the pinned calendar tools offer no conditional operation covering a complete page. the event listing's calendar update time does not identify the selected page. a malformed row beyond the visible window produces `invalid_response` on both initial and resumed reads.

retaining one fully validated page reduced model constructions from 12,500 to 250. four interleaved runs per version still transferred 98,874,050 bytes each including discovery. median completion was 1.129 seconds with current code and 1.162 seconds with reuse. the trial retained 1.95 mb of descriptions plus the models between callbacks. keep the current stateless projection.

fitting the rows with their actual continuation reduced a 250-calendar listing with 7,800-byte descriptions from 50 resource reads to 32. both versions returned all 1,000 short calendars in four reads. a local suffix still has to fetch the entire provider page to detect an edit outside the visible window.

close when that remaining repeated provider read can be removed while preserving whole-page freshness, omission counts, issued cursors and sparse-list coverage.

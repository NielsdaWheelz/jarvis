# full-size native drive downloads take seconds

a native attempt requesting a 100 mib file waits for the complete verified result.
on november 29 an installed macbook wheel took 2,201 ms from calling
`drive.download` through publication of the exact bytes. the prior version took
4,486 ms. a second pair took 2,621 ms before and 2,652 ms after. each
made six local transport requests. host load varied. these samples exclude
google network time and do not measure first feedback shown to the owner.

repeat the full-size file and a small control on an installed release. observe
the time from the owner's request to visible feedback separately from the time
to verified bytes. establish feedback within 400 ms for the full-size case and
record the remaining transfer time. synthetic measurements and byte counts are in
`~/Documents/code/.rehearsal-evidence/jarvis-drive-download-custody/limits-{base,final}/result.json`.

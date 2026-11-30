# a cold phone reads history to resolve an old held notice

after process death, an alert held in foreground chat may belong to a message outside the pages loaded at startup. android follows the older cursor until it finds every held message or exhausts history. each page costs a normal conversation read, including message text, proposals and attention. absent ids require the full walk. alerts found in the loaded pages cost zero extra requests.

on the mac, 1,251 synthetic rows on schema `0035` and a local installed api 36 app reproduced the walk. one deep or missing id required 25 supplemental reads, 2,826,420 response bytes and 125 sql statements in the service rehearsal. an experimental exact-id page for one old message cost 2,446 bytes. over six alternating loopback samples, the median was 6.9 ms versus 8.8 ms when the target was in the next page, and 7.5 ms versus 17.9 ms two pages back. one page saved bytes; the second saved a request.

the walk also reconciles shade entries it encounters. a question posted by the prior process can still be queued in android when the new process observes an empty shade. it can appear before a later ordinary page, on which a shown, settled question is removed. the exact-id shortcut could finish first and leave it behind. a current-process counter cannot establish absence of that prior request.

close when cold recovery avoids projecting unrelated history and preserves the foreground hold, posted reply, owed question and queued-post cases across process death, older hosts and unavailable reads. retain the next-open policy in [stale phone alerts](stale-phone-alerts.md).

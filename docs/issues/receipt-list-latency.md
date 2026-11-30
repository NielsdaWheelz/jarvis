# listing large retained receipts exceeds 400 ms

a receipt list renders two previews of up to 160 utf-8 bytes per item. for a linked google write, producing the result preview loads and validates the complete stored acknowledgement, including its original response digest. fifty valid acknowledgements with 131,015-byte responses required 6,626,000 canonical bytes across the stored arguments, contracts and results.

on macbook, the real receipt executor against an isolated migrated postgres database took 424 and 740 ms with 55 statements. after batching, it took 187 and 951 ms with 18 statements. the pairs exercised schema 0033 and 0032 respectively under varying concurrent build load. the provider supplied no live traffic. a page of 50 authoritative local uncertainty replies required zero action rows.

close when the full 50-acknowledgement list returns within 400 ms across repeated local measurements, while preserving the original preview, byte-limited continuation, action-identity checks and exact full acknowledgement on open.

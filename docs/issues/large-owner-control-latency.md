# large owner controls take more than 400 ms to confirm

on a macbook with a synthetic postgres 16 database at schema 0035, the installed
home api took 1.05 seconds to confirm a pause of 65,536 pending requests and
1.41 seconds to resume them. the transaction updates every affected request
before acknowledging the control. the returned receipt contains one command.
the browser starts displaying its pending state before the request completes.
these timings cover the local api through its response and exclude rendering.

repeat the normal owner pause, same-key retry and resume at increasing queue
sizes. close when the client gives measured truthful feedback within 400 ms and
the final outcome still follows the committed target set, native fence and
action disposition.

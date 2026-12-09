------------------------------ MODULE Pairing ------------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Scenario, Workers, Faults, BadCommit, BadReceipt, BadPriority, SerialInputs
ASSUME Scenario \in {"eight","cross","reverse","continue","reserved","four-jarvis","race"}
VARIABLES nodes, job, seen
vars == <<nodes, job, seen>>

\* 0 = mixed feed; positive = ordinary source conversation.
Threads == CASE Scenario = "eight" -> <<1,1,1,1,1,1,1,1>>
             [] Scenario = "cross" -> <<1,2,1,2,1,1>>
             [] Scenario = "reverse" -> <<1,1,1,1>>
             [] Scenario = "continue" -> <<1,2,1,2,1,1,1,1>>
             [] Scenario = "reserved" -> <<1,0,1,0>>
             [] Scenario = "four-jarvis" -> <<0,0,0,0>>
             [] Scenario = "race" -> <<0,0,0>>
Input == 1..Len(Threads)
Ids == 1..Len(nodes)
Ordinal(i) == Cardinality({j \in 1..i : Threads[j] = Threads[i]})
Hi(S) == CHOOSE i \in S : \A j \in S : j <= i
Lo(S) == CHOOSE i \in S : \A j \in S : i <= j
Mem(i) == nodes[i].m
Level(i) == nodes[i].l
Children(S) == UNION {nodes[i].kids : i \in S}
Free == Ids \ Children(Ids)
Origins(S) == {Threads[i] : i \in S}
OneNative(S) == Cardinality(Origins(S)) = 1 /\ 0 \notin Origins(S)
Private(i) == Level(i) = 0 /\ OneNative(Mem(i))
Ordinals(S) == {Ordinal(i) : i \in S}

\* Representative source certificate. Only its admitting authority may promise
\* local consecutiveness. The application must establish equivalent evidence.
Local(i,j) ==
    LET s == Mem(i) \cup Mem(j)
        ord == Ordinals(s)
    IN /\ i # j /\ Level(i) = Level(j) /\ OneNative(s)
       /\ Mem(i) \cap Mem(j) = {}
       /\ Cardinality(s) = Hi(ord) - Lo(ord) + 1
       /\ (Lo(ord) - 1) % (2 ^ (Level(i) + 1)) = 0
       /\ (Hi(Ordinals(Mem(i))) < Lo(Ordinals(Mem(j)))
           \/ Hi(Ordinals(Mem(j))) < Lo(Ordinals(Mem(i))))
Buddies(i) == {j \in Free : Local(i,j)}
OpenForModel(i) == ~Private(i) /\ Buddies(i) = {}
Pool(a,k) == {c \in Free : c < a /\ Level(c) = Level(a) /\
                          Hi(Mem(c)) <= k /\ OpenForModel(c)}
\* Context may contain consumed originals and groups at other levels.
Context(a) ==
    LET start == Lo(Mem(a))
        prev == {j \in 1..(start-1) : Threads[j] = Threads[start]}
    IN IF Cardinality(Origins(Mem(a))) # 1 \/ prev = {} THEN {}
       ELSE {c \in 1..(a-1) : Hi(prev) \in Mem(c) /\ Hi(Mem(c)) < start}
Blank(s) == [s |-> s,k |-> 0,g |-> {},c |-> 0,how |-> "none",pause |-> FALSE]
Ready == Blank("ready")
Done == Blank("done")
InFlight == {i \in Ids : job[i].s \in {"offer","read","write"} /\ ~job[i].pause}
Quiet == \A i \in Ids : job[i].s = "done"
Terminal == seen = Len(Threads) /\ Quiet
NoPark == \A i \in Ids : ~job[i].pause
LeafRow(i) == [m |-> {i},l |-> 0,kids |-> {},order |-> <<>>,k |-> i]
Order(a,c) == IF Lo(Mem(a)) < Lo(Mem(c)) THEN <<a,c>> ELSE <<c,a>>
\* Reachable cross-chat prefix: A1,B1,A2,B2 admitted; A1+A2 and B1+B2
\* published locally in that order. A3,A4 remain outside the initial cutoff.
CrossPrefix == <<LeafRow(1),LeafRow(2),LeafRow(3),LeafRow(4),
                 [m |-> {1,3},l |-> 1,kids |-> {1,3},order |-> <<1,3>>,k |-> 4],
                 [m |-> {2,4},l |-> 1,kids |-> {2,4},order |-> <<2,4>>,k |-> 4]>>
ContinuePrefix == Append(CrossPrefix, [m |-> {1,2,3,4},l |-> 2,kids |-> {5,6},order |-> <<5,6>>,k |-> 4])
Init == IF Scenario="cross"
        THEN /\ nodes=CrossPrefix /\ job= <<Done,Done,Done,Done,Ready,Ready>> /\ seen=4
        ELSE IF Scenario="reverse" THEN
          /\ nodes= <<LeafRow(4),LeafRow(3),LeafRow(2),LeafRow(1)>>
          /\ job= <<Ready,Ready,Ready,Ready>> /\ seen=4
        ELSE IF Scenario="continue" THEN
          /\ nodes=ContinuePrefix /\ job= <<Done,Done,Done,Done,Done,Done,Done>> /\ seen=4
        ELSE /\ nodes= <<>> /\ job= <<>> /\ seen=0
Admit ==
    /\ seen < Len(Threads) /\ (~SerialInputs \/ Quiet)
    /\ seen' = seen+1
    /\ nodes' = Append(nodes,LeafRow(seen+1))
    /\ job' = Append(job,Ready)
Offer(a) ==
    /\ job[a] = Ready /\ Cardinality(InFlight) < Workers
    /\ job' = [job EXCEPT ![a] =
        IF a \notin Free THEN Done ELSE
        IF Buddies(a) # {} THEN
          LET c == CHOOSE j \in Buddies(a) : TRUE
          IN [Ready EXCEPT !.s = "write",!.k = seen,!.g = {c},!.c = c,!.how = "local"]
        ELSE IF Private(a) \/ Pool(a,seen) = {} THEN Done
        ELSE [Ready EXCEPT !.s = "offer",!.k = seen,!.g = (Context(a) \cap Pool(a,seen))]]
    /\ UNCHANGED <<nodes,seen>>
Read(a) ==
    /\ job[a].s = "offer" /\ ~job[a].pause
    \* One completed scoped search abstracts any bounded sequence of reads.
    /\ \E hits \in SUBSET Pool(a,job[a].k):
          job' = [job EXCEPT ![a].s = "read", ![a].g = @ \cup hits]
    /\ UNCHANGED <<nodes,seen>>
Choose(a) ==
    /\ job[a].s \in {"offer","read"} /\ ~job[a].pause
    /\ \E c \in IF BadReceipt THEN (job[a].g \cup Context(a)) ELSE job[a].g :
         job' = [job EXCEPT ![a].s = "write", ![a].c = c,
                           ![a].how = IF job[a].s="offer" THEN "first" ELSE "search"]
    /\ UNCHANGED <<nodes,seen>>
Abstain(a) ==
    /\ (job[a].s = "read" \/ (job[a].s = "offer" /\ Pool(a,job[a].k) \subseteq job[a].g))
    /\ ~job[a].pause
    /\ job' = [job EXCEPT ![a] = Done]
    /\ UNCHANGED <<nodes,seen>>
Valid(a,c) ==
    /\ (BadCommit \/ {a,c} \subseteq Free)
    /\ IF job[a].how = "local" THEN Local(a,c)
       ELSE BadPriority \/ (OpenForModel(a) /\ OpenForModel(c))
Write(a) ==
    /\ job[a].s="write" /\ ~job[a].pause
    /\ LET c == job[a].c
       IN IF Valid(a,c) THEN
             /\ nodes' = Append(nodes,[m |-> Mem(a) \cup Mem(c),l |-> Level(a)+1,
                                      kids |-> {a,c}, order |-> Order(a,c), k |-> job[a].k])
             /\ job' = Append([job EXCEPT ![a]=Done],Ready)
          ELSE /\ UNCHANGED nodes /\ job' = [job EXCEPT ![a]=Ready]
    /\ UNCHANGED seen
Park(a) == /\ Faults /\ a \in InFlight
           /\ job' = [job EXCEPT ![a].pause=TRUE] /\ UNCHANGED <<nodes,seen>>
Recover(a) == /\ job[a].pause /\ Cardinality(InFlight) < Workers
              /\ job' = [job EXCEPT ![a].pause=FALSE] /\ UNCHANGED <<nodes,seen>>
Step(a) == Offer(a) \/ Read(a) \/ Choose(a) \/ Abstain(a) \/ Write(a) \/ Park(a) \/ Recover(a)
Next == Admit \/ \E a \in Ids : Step(a)
Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

EqualBinary == \A p \in Ids : Cardinality(Mem(p)) = 2 ^ Level(p) /\
   IF nodes[p].kids = {} THEN Level(p)=0 ELSE
    /\ Cardinality(nodes[p].kids)=2
    /\ \A c \in nodes[p].kids : c<p /\ Level(c)+1=Level(p)
    /\ Mem(p) = UNION {Mem(c): c \in nodes[p].kids}
    /\ Hi(Mem(p)) <= nodes[p].k
ChildOrder == \A i \in Ids : IF nodes[i].kids = {} THEN nodes[i].order = <<>> ELSE
    LET o == nodes[i].order IN /\ Len(o)=2 /\ {o[1],o[2]}=nodes[i].kids
                               /\ Lo(Mem(o[1])) < Lo(Mem(o[2]))
SingleParent == \A c \in Ids : Cardinality({p \in Ids : c \in nodes[p].kids}) <= 1
Admission == LET leaves == {n \in Ids: Level(n)=0}
             IN /\ {Hi(Mem(i)): i \in leaves} = 1..seen
                /\ Cardinality(leaves)=seen
Priority == \A p \in Ids: LET kids == nodes[p].kids
                              before == 1..(p-1)
                              available == before \ Children(before)
                          IN \A c \in kids: \A n \in available: Local(c,n) => n \in kids
PointInTime == \A r \in 0..Len(nodes), k \in 0..seen :
    LET inview == {i \in 1..r : Hi(Mem(i)) <= k}
        roots == inview \ Children(inview)
        admitted == {i \in inview : Level(i)=0}
    IN /\ UNION {Mem(i): i \in roots} = UNION {Mem(i): i \in admitted}
       /\ \A a,b \in roots : a=b \/ Mem(a) \cap Mem(b)={}
OnlyIssued == \A a \in Ids : job[a].s # "write" \/
    /\ job[a].c \in job[a].g
    /\ Hi(Mem(job[a].c)) <= job[a].k
    /\ Level(a) = Level(job[a].c)
    /\ IF job[a].how="local" THEN Local(a,job[a].c)
       ELSE ~Private(a) /\ ~Private(job[a].c)
Settles == (<>[]NoPark) => <>Terminal
\* These deliberately false assertions give concrete non-vacuity witnesses.
NoEight == \A a \in Ids : Level(a) < 3
NoMixedFour == \A a \in Ids : Level(a) < 2 \/ Cardinality(Origins(Mem(a)))=1
NoBlockedChoice == \A a \in Ids : job[a].s # "write" \/ job[a].how = "local" \/
                           (Buddies(a) = {} /\ Buddies(job[a].c) = {})
=============================================================================

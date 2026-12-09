--------------------------- MODULE ChatSnapshots ---------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Scenario, Workers, BadBinding, BadZoom, BadUpperCommit, BadEarlyOffer
VARIABLES admitted, localReady, offers, nodes
vars == <<admitted, localReady, offers, nodes>>

Chats == 1..4
Start == CASE Scenario = "wide" -> <<5,20,0,0>>
           [] Scenario = "history" -> <<6,2,3,0>>
           [] OTHER -> <<5,2,1,0>>
Limit == CASE Scenario = "wide" -> <<6,20,0,0>>
           [] Scenario = "history" -> Start
           [] OTHER -> <<7,2,1,1>>
Sizes == {1,2,4,8,16,32}
Prefix(c,n) == {<<c,i>> : i \in 1..n}
Blocks(n) == {b \in (1..n) \X Sizes :
    (b[1]-1) % b[2] = 0 /\ b[1]+b[2]-1 <= n}
Parts(b) == b[1]..(b[1]+b[2]-1)
Frontier(n) == {b \in Blocks(n) :
    ~\E parent \in Blocks(n) : (b # parent /\ Parts(b) \subseteq Parts(parent))}
Snapshot(c) == [chat |-> c, upto |-> admitted[c]]
Members(s) == Prefix(s.chat,s.upto)
Zoom(s) == IF BadZoom THEN Prefix(s.chat,admitted[s.chat]) ELSE Members(s)

Ids == 1..Len(nodes)
Kids(n) == {n.kids[i] : i \in 1..Len(n.kids)}
Roots == Ids \ UNION {Kids(nodes[i]) : i \in Ids}
ChatsOf(cells) == {s.chat : s \in cells}
RootCells == UNION {nodes[i].cells : i \in Roots}
Pinned == ChatsOf(RootCells)
Contents(i) == UNION {Members(s) : s \in nodes[i].cells}
RECURSIVE SumParts(_)
SumParts(cells) == IF cells = {} THEN 0
                   ELSE LET s == CHOOSE j \in cells : TRUE
                        IN s.upto + SumParts(cells \ {s})
Unbound == {c \in Chats : admitted[c] > 0 /\ c \notin Pinned}
Blank == [kind |-> "ready", cells |-> {}, kids |-> <<>>]
PinnedEnd(c) == IF c \notin Pinned THEN 0
                ELSE (CHOOSE cell \in RootCells : cell.chat=c).upto
Suffix(c) == {<<c,n>> : n \in (PinnedEnd(c)+1)..admitted[c]}

Init == /\ admitted = Start
        /\ localReady = (Scenario # "history")
        /\ offers = [w \in Workers |-> Blank]
        /\ nodes = <<>>

Admit(c) == /\ admitted[c] < Limit[c]
            /\ admitted' = [admitted EXCEPT ![c] = @+1]
            /\ UNCHANGED <<localReady,offers,nodes>>

FinishNative == /\ ~localReady
                /\ localReady' = TRUE
                /\ UNCHANGED <<admitted,offers,nodes>>

\* A model selects two issued chat handles at a capture cut. Offers may race.
Offer(w) == /\ offers[w].kind = "ready"
            /\ (localReady \/ BadEarlyOffer)
            /\ \E a,b \in Unbound : /\ a < b
                 /\ offers' = [offers EXCEPT ![w] =
                     [Blank EXCEPT !.kind = "snapshot", !.cells = {Snapshot(a), Snapshot(b)}]]
            /\ UNCHANGED <<admitted,localReady,nodes>>

OfferUpper(w) == /\ offers[w].kind = "ready"
                 /\ \E a,b \in Roots : /\ a < b /\ nodes[a].width = nodes[b].width
                      /\ offers' = [offers EXCEPT ![w] =
                           [Blank EXCEPT !.kind = "upper", !.kids = <<a,b>>]]
                 /\ UNCHANGED <<admitted,localReady,nodes>>

Publish(w) == /\ offers[w].kind # "ready"
              /\ LET o == offers[w]
                  IN IF o.kind = "snapshot" THEN
                       IF BadBinding \/ ChatsOf(o.cells) \cap Pinned = {}
                       THEN nodes' = Append(nodes,[cells |-> o.cells, kids |-> <<>>, width |-> 2])
                       ELSE UNCHANGED nodes
                     ELSE
                       LET a == o.kids[1]
                           b == o.kids[2]
                       IN IF BadUpperCommit \/ {a,b} \subseteq Roots
                          THEN nodes' = Append(nodes,[cells |-> nodes[a].cells \cup nodes[b].cells,
                                                       kids |-> <<a,b>>, width |-> 2 * nodes[a].width])
                          ELSE UNCHANGED nodes
              /\ offers' = [offers EXCEPT ![w] = Blank]
              /\ UNCHANGED <<admitted,localReady>>

Next == FinishNative
        \/ (\E c \in Chats : Admit(c))
        \/ (\E w \in Workers : Offer(w) \/ OfferUpper(w) \/ Publish(w))
Spec == Init /\ [][Next]_vars

\* Arithmetic lemma for maximal aligned dyadic ranges at a frozen end.
\* Domain isolation, local publication revisions and source and cursor validation
\* require PostgreSQL rehearsals.
LocalPartition == \A n \in 0..20 :
    /\ UNION {Parts(b) : b \in Frontier(n)} = 1..n
    /\ \A a,b \in Frontier(n) : a=b \/ Parts(a) \cap Parts(b) = {}

FrozenZoom == \A i \in Ids : \A s \in nodes[i].cells :
    /\ s.upto <= admitted[s.chat]
    /\ Zoom(s) = Members(s)

OneChatInBriefing == \A a,b \in Roots :
    a=b \/ (ChatsOf(nodes[a].cells) \cap ChatsOf(nodes[b].cells) = {})

SingleUpperParent == \A c \in Ids :
    Cardinality({i \in Ids : c \in Kids(nodes[i])}) <= 1

NoEarlySnapshot == localReady \/ (nodes = <<>> /\ \A w \in Workers : offers[w] = Blank)

PositionalCoverage ==
    LET grouped == UNION {Contents(i) : i \in Roots}
        local == UNION {Suffix(c) : c \in Chats}
    IN /\ grouped \cap local = {}
       /\ grouped \cup local = UNION {Prefix(c,admitted[c]) : c \in Chats}

Counts == \A i \in Ids :
    /\ nodes[i].width = Cardinality(ChatsOf(nodes[i].cells))
    /\ Cardinality(Contents(i)) = SumParts(nodes[i].cells)
    /\ IF nodes[i].kids = <<>>
          THEN nodes[i].width = 2
          ELSE LET a == nodes[i].kids[1]
                   b == nodes[i].kids[2]
               IN /\ a<b /\ b<i /\ nodes[a].width=nodes[b].width
                  /\ nodes[i].width=2*nodes[a].width
                  /\ Contents(i)=Contents(a) \cup Contents(b)

\* Deliberately false invariants give the two non-vacuity witnesses.
NoFrozenWidePairAfterAppend == \A i \in Ids :
    ~(admitted[1]=6 /\ nodes[i].width=2 /\ Cardinality(Contents(i))=25
      /\ [chat |-> 1, upto |-> 5] \in nodes[i].cells)
NoFourChats == \A i \in Ids : nodes[i].width < 4
=============================================================================

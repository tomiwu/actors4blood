------------------------------ MODULE Stream ------------------------------
\* One stream edge with a bounded buffer: demand, back-pressure and cancellation (contracts STR-4 to STR-10).
\* The pump holds the unsent elements. The sink actor mailbox is the buffer. An element moves, so it has one place.
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Capacity, Count
ASSUME Capacity \in Nat \ {0}
ASSUME Count \in Nat

VARIABLES source, credit, buffer, delivered, released, cancelled, ended
vars == <<source, credit, buffer, delivered, released, cancelled, ended>>

Range(s) == {s[i] : i \in DOMAIN s}
Items == [i \in 1..Count |-> i]

Init == /\ source = Items /\ credit = Capacity /\ buffer = <<>> /\ delivered = <<>> /\ released = <<>>
        /\ cancelled = FALSE /\ ended = FALSE

\* The pump sends an element only when the sink granted demand. The send moves the element into the buffer.
Emit == /\ ~cancelled /\ source /= <<>> /\ credit > 0
        /\ buffer' = Append(buffer, Head(source)) /\ source' = Tail(source) /\ credit' = credit - 1
        /\ UNCHANGED <<delivered, released, cancelled, ended>>

\* The sink takes the oldest element. After a cancel it gives the element to the release hook, not to the handler.
Handle == /\ buffer /= <<>>
          /\ \/ ~cancelled /\ delivered' = Append(delivered, Head(buffer)) /\ UNCHANGED released
             \/ cancelled /\ released' = Append(released, Head(buffer)) /\ UNCHANGED delivered
          /\ buffer' = Tail(buffer) /\ credit' = credit + 1
          /\ UNCHANGED <<source, cancelled, ended>>

Cancel == /\ ~cancelled /\ ~ended /\ cancelled' = TRUE
          /\ UNCHANGED <<source, credit, buffer, delivered, released, ended>>

\* The pump gives each element that it did not send to the release hook.
Drain == /\ cancelled /\ source /= <<>>
         /\ released' = released \o source /\ source' = <<>>
         /\ UNCHANGED <<credit, buffer, delivered, cancelled, ended>>

Finish == /\ ~ended /\ source = <<>> /\ buffer = <<>> /\ ended' = TRUE
          /\ UNCHANGED <<source, credit, buffer, delivered, released, cancelled>>

Done == ended /\ UNCHANGED vars

Next == Emit \/ Handle \/ Cancel \/ Drain \/ Finish \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Emit) /\ WF_vars(Handle) /\ WF_vars(Drain) /\ WF_vars(Finish)

TypeOK == /\ source \in Seq(Nat) /\ buffer \in Seq(Nat) /\ delivered \in Seq(Nat) /\ released \in Seq(Nat)
          /\ credit \in Nat /\ cancelled \in BOOLEAN /\ ended \in BOOLEAN

BoundedBuffer == Len(buffer) <= Capacity

\* Granted demand and buffered elements together never pass the capacity, so a send never finds the buffer full.
CreditFitsBuffer == credit + Len(buffer) <= Capacity

\* Each element is in exactly one place: the source, the buffer, the handler results or the release hook.
NoLoss == LET all == delivered \o released \o buffer \o source
          IN /\ Len(all) = Cardinality(Range(all)) /\ Range(all) = Range(Items)

\* The sink handles the elements in source order.
DeliveredInOrder == \A i, j \in DOMAIN delivered : i < j => delivered[i] < delivered[j]

\* When the stream has ended, no element stays in the buffer or in the source.
EndedMeansEmpty == ended => buffer = <<>> /\ source = <<>>

NoDeliveryAfterCancel == [][cancelled => delivered' = delivered]_vars

\* After a cancel the buffer only shrinks, so the pump sends nothing more.
CancelStopsEmit == [][cancelled => Len(buffer') <= Len(buffer)]_vars

EndsEventually == <>ended
CancelDrains == cancelled ~> (buffer = <<>> /\ source = <<>>)
=============================================================================

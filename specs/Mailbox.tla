------------------------------ MODULE Mailbox ------------------------------
\* Bounded mailbox of one actor (contracts MBX-3 to MBX-6, SUP-7). A message moves, so each one has one place.
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Capacity, Msgs
ASSUME Capacity \in Nat \ {0}

VARIABLES mailbox, unsent, waiting, accepted, handled, dead, rejected, status
vars == <<mailbox, unsent, waiting, accepted, handled, dead, rejected, status>>

Range(s) == {s[i] : i \in DOMAIN s}
HasSpace == status = "Running" /\ Len(mailbox) < Capacity

Init == /\ mailbox = <<>> /\ unsent = Msgs /\ waiting = {} /\ accepted = <<>>
        /\ handled = <<>> /\ dead = <<>> /\ rejected = {} /\ status = "Running"

Enqueue(m) == mailbox' = Append(mailbox, m) /\ accepted' = Append(accepted, m)

TryTell(m) == /\ m \in unsent /\ unsent' = unsent \ {m}
              /\ \/ HasSpace /\ Enqueue(m) /\ UNCHANGED rejected
                 \/ ~HasSpace /\ rejected' = rejected \cup {m} /\ UNCHANGED <<mailbox, accepted>>
              /\ UNCHANGED <<waiting, handled, dead, status>>

Tell(m) == /\ m \in unsent /\ unsent' = unsent \ {m}
           /\ \/ HasSpace /\ Enqueue(m) /\ UNCHANGED <<rejected, waiting>>
              \/ status = "Stopped" /\ rejected' = rejected \cup {m} /\ UNCHANGED <<mailbox, accepted, waiting>>
              \/ status = "Running" /\ ~HasSpace /\ waiting' = waiting \cup {m} /\ UNCHANGED <<mailbox, accepted, rejected>>
           /\ UNCHANGED <<handled, dead, status>>

Resume(m) == /\ m \in waiting /\ waiting' = waiting \ {m}
             /\ \/ HasSpace /\ Enqueue(m) /\ UNCHANGED rejected
                \/ status = "Stopped" /\ rejected' = rejected \cup {m} /\ UNCHANGED <<mailbox, accepted>>
             /\ UNCHANGED <<unsent, handled, dead, status>>

\* The timeout of a waiting tell. It can end the wait at any time, also when there is space.
GiveUp(m) == /\ m \in waiting /\ waiting' = waiting \ {m} /\ rejected' = rejected \cup {m}
             /\ UNCHANGED <<mailbox, unsent, accepted, handled, dead, status>>

Handle == /\ status = "Running" /\ mailbox /= <<>>
          /\ handled' = Append(handled, Head(mailbox)) /\ mailbox' = Tail(mailbox)
          /\ UNCHANGED <<unsent, waiting, accepted, dead, rejected, status>>

Stop == /\ status = "Running" /\ status' = "Stopped"
        /\ dead' = dead \o mailbox /\ mailbox' = <<>>
        /\ UNCHANGED <<unsent, waiting, accepted, handled, rejected>>

Done == /\ unsent = {} /\ waiting = {} /\ mailbox = <<>> /\ UNCHANGED vars

Next == \/ \E m \in Msgs : TryTell(m) \/ Tell(m) \/ Resume(m) \/ GiveUp(m)
        \/ Handle \/ Stop \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Handle) /\ \A m \in Msgs : WF_vars(GiveUp(m))

TypeOK == /\ mailbox \in Seq(Msgs) /\ accepted \in Seq(Msgs) /\ handled \in Seq(Msgs) /\ dead \in Seq(Msgs)
          /\ unsent \subseteq Msgs /\ waiting \subseteq Msgs /\ rejected \subseteq Msgs
          /\ status \in {"Running", "Stopped"}

BoundedMailbox == Len(mailbox) <= Capacity

\* Each message is in exactly one place, and no message is twice in the accepted log.
NoLossNoDuplicate ==
    /\ Len(accepted) = Cardinality(Range(accepted))
    /\ unsent \cap waiting = {} /\ unsent \cap Range(accepted) = {} /\ unsent \cap rejected = {}
    /\ waiting \cap Range(accepted) = {} /\ waiting \cap rejected = {} /\ Range(accepted) \cap rejected = {}
    /\ unsent \cup waiting \cup Range(accepted) \cup rejected = Msgs

\* Handled and dead-lettered messages keep the accepted order.
FifoOrder == handled \o dead \o mailbox = accepted

StoppedIsClosed == status = "Stopped" => mailbox = <<>>

AcceptedIsHandled == \A m \in Msgs : (m \in Range(accepted)) ~> (m \in Range(handled) \/ m \in Range(dead))
TellEndsWaiting == \A m \in Msgs : (m \in waiting) ~> (m \notin waiting)
=============================================================================

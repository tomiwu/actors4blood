----------------------------- MODULE AskReply -----------------------------
\* Ask and linear Reply (contracts RPL-1 to RPL-5, SUP-7). Each ask has one Reply, and the Reply ends exactly once.
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Capacity, Asks
ASSUME Capacity \in Nat \ {0}

\* res: what the asker sees. rep: the Reply. ends: how often the Reply ended.
VARIABLES mailbox, idle, res, rep, ends, status
vars == <<mailbox, idle, res, rep, ends, status>>

Range(s) == {s[i] : i \in DOMAIN s}
Outcomes == {"Waiting", "Value", "Abandoned", "Timeout", "Full", "Stopped"}

Init == /\ mailbox = <<>> /\ idle = Asks /\ status = "Running"
        /\ res = [a \in Asks |-> "Waiting"] /\ rep = [a \in Asks |-> "None"] /\ ends = [a \in Asks |-> 0]

\* The asker decides its result only once, and only while it still waits.
Settle(a, r) == res' = [res EXCEPT ![a] = IF res[a] = "Waiting" THEN r ELSE res[a]]
End(a, state) == rep' = [rep EXCEPT ![a] = state] /\ ends' = [ends EXCEPT ![a] = @ + 1]

Ask(a) == /\ a \in idle /\ idle' = idle \ {a}
          /\ \/ status = "Running" /\ Len(mailbox) < Capacity
                /\ mailbox' = Append(mailbox, a) /\ rep' = [rep EXCEPT ![a] = "Open"]
                /\ UNCHANGED <<res, ends, status>>
             \/ status = "Running" /\ Len(mailbox) = Capacity /\ UNCHANGED <<mailbox, status>>
                /\ res' = [res EXCEPT ![a] = "Full"] /\ End(a, "Cancelled")
             \/ status = "Stopped" /\ UNCHANGED <<mailbox, status>>
                /\ res' = [res EXCEPT ![a] = "Stopped"] /\ End(a, "Cancelled")

Timeout(a) == /\ res[a] = "Waiting" /\ rep[a] = "Open" /\ Settle(a, "Timeout")
              /\ UNCHANGED <<mailbox, idle, rep, ends, status>>

Answer == /\ status = "Running" /\ mailbox /= <<>>
          /\ LET a == Head(mailbox) IN Settle(a, "Value") /\ End(a, "Sent")
          /\ mailbox' = Tail(mailbox) /\ UNCHANGED <<idle, status>>

Cancel == /\ status = "Running" /\ mailbox /= <<>>
          /\ LET a == Head(mailbox) IN Settle(a, "Abandoned") /\ End(a, "Cancelled")
          /\ mailbox' = Tail(mailbox) /\ UNCHANGED <<idle, status>>

Stop == /\ status = "Running" /\ status' = "Stopped"
        /\ res' = [a \in Asks |-> IF a \in Range(mailbox) /\ res[a] = "Waiting" THEN "Abandoned" ELSE res[a]]
        /\ rep' = [a \in Asks |-> IF a \in Range(mailbox) THEN "Cancelled" ELSE rep[a]]
        /\ ends' = [a \in Asks |-> IF a \in Range(mailbox) THEN ends[a] + 1 ELSE ends[a]]
        /\ mailbox' = <<>> /\ UNCHANGED idle

Done == /\ idle = {} /\ mailbox = <<>> /\ UNCHANGED vars

Next == \/ \E a \in Asks : Ask(a) \/ Timeout(a)
        \/ Answer \/ Cancel \/ Stop \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Answer \/ Cancel) /\ \A a \in Asks : WF_vars(Ask(a)) /\ WF_vars(Timeout(a))

TypeOK == /\ mailbox \in Seq(Asks) /\ idle \subseteq Asks /\ status \in {"Running", "Stopped"}
          /\ res \in [Asks -> Outcomes] /\ ends \in [Asks -> 0..1]
          /\ rep \in [Asks -> {"None", "Open", "Sent", "Cancelled"}]

BoundedMailbox == Len(mailbox) <= Capacity

NoDuplicate == Len(mailbox) = Cardinality(Range(mailbox))

\* An open Reply is in the mailbox, and every ended Reply ended once.
ReplyEndsOnce == \A a \in Asks : /\ (rep[a] = "Open") = (a \in Range(mailbox))
                                 /\ ends[a] = IF rep[a] \in {"Sent", "Cancelled"} THEN 1 ELSE 0

\* A sent Reply gives a value, or the asker had timed out. A cancelled Reply never gives a value.
ResultMatchesReply == \A a \in Asks :
    /\ rep[a] = "Sent" => res[a] \in {"Value", "Timeout"}
    /\ rep[a] = "Cancelled" => res[a] \in {"Abandoned", "Timeout", "Full", "Stopped"}

AskGetsResult == \A a \in Asks : (a \notin idle) ~> (res[a] /= "Waiting")
ReplyEnds == \A a \in Asks : (rep[a] = "Open") ~> (rep[a] \in {"Sent", "Cancelled"})
=============================================================================

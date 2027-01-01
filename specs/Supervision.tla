----------------------------- MODULE Supervision -----------------------------
\* Supervision of declared errors (contracts SUP-1 to SUP-7) for an actor that answers asks.
\* A restart keeps the mailbox, so it keeps each open Reply. Stop and escalate cancel each open Reply.
\* The window of the restart limit never ends in this model. This is the worst case.
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Capacity, Asks, Policy, MaxRestarts
ASSUME Capacity \in Nat \ {0} /\ Policy \in {"Restart", "Stop"} /\ MaxRestarts \in Nat

VARIABLES mailbox, idle, res, rep, ends, status, restarts
vars == <<mailbox, idle, res, rep, ends, status, restarts>>

Range(s) == {s[i] : i \in DOMAIN s}
Outcomes == {"Waiting", "Value", "Abandoned", "Timeout", "Full", "Stopped"}

Init == /\ mailbox = <<>> /\ idle = Asks /\ status = "Running" /\ restarts = 0
        /\ res = [a \in Asks |-> "Waiting"] /\ rep = [a \in Asks |-> "None"] /\ ends = [a \in Asks |-> 0]

Settle(S, r) == res' = [a \in Asks |-> IF a \in S /\ res[a] = "Waiting" THEN r ELSE res[a]]
End(S, state) == /\ rep' = [a \in Asks |-> IF a \in S THEN state ELSE rep[a]]
                 /\ ends' = [a \in Asks |-> IF a \in S THEN ends[a] + 1 ELSE ends[a]]
Refuse(a, r) == Settle({a}, r) /\ End({a}, "Cancelled") /\ UNCHANGED mailbox

Ask(a) == /\ a \in idle /\ idle' = idle \ {a} /\ UNCHANGED <<status, restarts>>
          /\ \/ status = "Running" /\ Len(mailbox) < Capacity
                /\ mailbox' = Append(mailbox, a) /\ rep' = [rep EXCEPT ![a] = "Open"] /\ UNCHANGED <<res, ends>>
             \/ status = "Running" /\ Len(mailbox) = Capacity /\ Refuse(a, "Full")
             \/ status /= "Running" /\ Refuse(a, "Stopped")

Timeout(a) == /\ res[a] = "Waiting" /\ rep[a] = "Open" /\ Settle({a}, "Timeout")
              /\ UNCHANGED <<mailbox, idle, rep, ends, status, restarts>>

Answer == /\ status = "Running" /\ mailbox /= <<>>
          /\ Settle({Head(mailbox)}, "Value") /\ End({Head(mailbox)}, "Sent")
          /\ mailbox' = Tail(mailbox) /\ UNCHANGED <<idle, status, restarts>>

\* The handler cancels its Reply and returns a declared error. Then the directive applies (SUP-4 to SUP-7).
Fail == /\ status = "Running" /\ mailbox /= <<>> /\ UNCHANGED idle
        /\ \/ Policy = "Restart" /\ restarts < MaxRestarts /\ restarts' = restarts + 1
              /\ Settle({Head(mailbox)}, "Abandoned") /\ End({Head(mailbox)}, "Cancelled")
              /\ mailbox' = Tail(mailbox) /\ UNCHANGED status
           \/ Policy = "Restart" /\ restarts < MaxRestarts /\ restarts' = restarts + 1
              /\ Settle(Range(mailbox), "Abandoned") /\ End(Range(mailbox), "Cancelled")
              /\ mailbox' = <<>> /\ status' = "InitFailed"
           \/ (Policy /= "Restart" \/ restarts = MaxRestarts) /\ UNCHANGED restarts
              /\ Settle(Range(mailbox), "Abandoned") /\ End(Range(mailbox), "Cancelled")
              /\ mailbox' = <<>> /\ status' = "Directive"

Done == /\ idle = {} /\ mailbox = <<>> /\ UNCHANGED vars

Next == \/ \E a \in Asks : Ask(a) \/ Timeout(a)
        \/ Answer \/ Fail \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Answer \/ Fail) /\ \A a \in Asks : WF_vars(Ask(a)) /\ WF_vars(Timeout(a))

TypeOK == /\ mailbox \in Seq(Asks) /\ idle \subseteq Asks /\ restarts \in 0..MaxRestarts
          /\ status \in {"Running", "Directive", "InitFailed"}
          /\ res \in [Asks -> Outcomes] /\ ends \in [Asks -> 0..1]
          /\ rep \in [Asks -> {"None", "Open", "Sent", "Cancelled"}]

BoundedMailbox == Len(mailbox) <= Capacity
NoDuplicate == Len(mailbox) = Cardinality(Range(mailbox))
StoppedIsClosed == status /= "Running" => mailbox = <<>>

\* Each open Reply is in the mailbox. No restart and no stop loses one, and each Reply ends once.
ReplyEndsOnce == \A a \in Asks : /\ (rep[a] = "Open") = (a \in Range(mailbox))
                                 /\ ends[a] = IF rep[a] \in {"Sent", "Cancelled"} THEN 1 ELSE 0

ResultMatchesReply == \A a \in Asks :
    /\ rep[a] = "Sent" => res[a] \in {"Value", "Timeout"}
    /\ rep[a] = "Cancelled" => res[a] \in {"Abandoned", "Timeout", "Full", "Stopped"}

\* A restart removes only the failed message. The pending messages stay.
RestartKeepsMailbox == [][(status = "Running" /\ status' = "Running" /\ restarts' = restarts + 1) => mailbox' = Tail(mailbox)]_vars

AskGetsResult == \A a \in Asks : (a \notin idle) ~> (res[a] /= "Waiting")
ReplyEnds == \A a \in Asks : (rep[a] = "Open") ~> (rep[a] \in {"Sent", "Cancelled"})
=============================================================================

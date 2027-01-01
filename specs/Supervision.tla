----------------------------- MODULE Supervision -----------------------------
\* Supervision of declared errors, stop requests and watchers (contracts SUP-1 to SUP-10 and LIF-1 to LIF-6) for an actor that answers asks.
\* A restart keeps the mailbox, so it keeps each open Reply. Stop and escalate cancel each open Reply.
\* The window of the restart limit never ends in this model. This is the worst case.
EXTENDS Naturals, Sequences, FiniteSets

\* A stop request waits behind the messages that were in the mailbox before it (ahead). One watcher gets one notice.
CONSTANTS Capacity, Asks, Policy, MaxRestarts, Child
ASSUME Capacity \in Nat \ {0} /\ Policy \in {"Restart", "Stop"} /\ MaxRestarts \in Nat
ASSUME Child \in {"Permanent", "Transient", "Temporary"}

VARIABLES mailbox, idle, res, rep, ends, status, restarts, halting, ahead, notices
vars == <<mailbox, idle, res, rep, ends, status, restarts, halting, ahead, notices>>
aux == <<halting, ahead, notices>>

\* A temporary child never restarts (SUP-9).
Effective == IF Child = "Temporary" THEN "Stop" ELSE Policy
Less(n) == IF n > 0 THEN n - 1 ELSE 0

Range(s) == {s[i] : i \in DOMAIN s}
Outcomes == {"Waiting", "Value", "Abandoned", "Timeout", "Full", "Stopped"}

Init == /\ mailbox = <<>> /\ idle = Asks /\ status = "Running" /\ restarts = 0
        /\ halting = FALSE /\ ahead = 0 /\ notices = 0
        /\ res = [a \in Asks |-> "Waiting"] /\ rep = [a \in Asks |-> "None"] /\ ends = [a \in Asks |-> 0]

Settle(S, r) == res' = [a \in Asks |-> IF a \in S /\ res[a] = "Waiting" THEN r ELSE res[a]]
End(S, state) == /\ rep' = [a \in Asks |-> IF a \in S THEN state ELSE rep[a]]
                 /\ ends' = [a \in Asks |-> IF a \in S THEN ends[a] + 1 ELSE ends[a]]
Refuse(a, r) == Settle({a}, r) /\ End({a}, "Cancelled") /\ UNCHANGED mailbox

Ask(a) == /\ a \in idle /\ idle' = idle \ {a} /\ UNCHANGED <<status, restarts, aux>>
          /\ \/ status = "Running" /\ Len(mailbox) < Capacity
                /\ mailbox' = Append(mailbox, a) /\ rep' = [rep EXCEPT ![a] = "Open"] /\ UNCHANGED <<res, ends>>
             \/ status = "Running" /\ Len(mailbox) = Capacity /\ Refuse(a, "Full")
             \/ status /= "Running" /\ Refuse(a, "Stopped")

Timeout(a) == /\ res[a] = "Waiting" /\ rep[a] = "Open" /\ Settle({a}, "Timeout")
              /\ UNCHANGED <<mailbox, idle, rep, ends, status, restarts, aux>>

Answer == /\ status = "Running" /\ mailbox /= <<>>
          /\ Settle({Head(mailbox)}, "Value") /\ End({Head(mailbox)}, "Sent")
          /\ mailbox' = Tail(mailbox) /\ UNCHANGED <<idle, status, restarts, halting, notices>> /\ ahead' = Less(ahead)

\* The handler cancels its Reply and returns a declared error. Then the directive applies (SUP-4 to SUP-7).
Fail == /\ status = "Running" /\ mailbox /= <<>> /\ UNCHANGED <<idle, halting, notices>> /\ ahead' = Less(ahead)
        /\ \/ Effective = "Restart" /\ restarts < MaxRestarts /\ restarts' = restarts + 1
              /\ Settle({Head(mailbox)}, "Abandoned") /\ End({Head(mailbox)}, "Cancelled")
              /\ mailbox' = Tail(mailbox) /\ UNCHANGED status
           \/ Effective = "Restart" /\ restarts < MaxRestarts /\ restarts' = restarts + 1
              /\ Settle(Range(mailbox), "Abandoned") /\ End(Range(mailbox), "Cancelled")
              /\ mailbox' = <<>> /\ status' = "InitFailed"
           \/ (Effective /= "Restart" \/ restarts = MaxRestarts) /\ UNCHANGED restarts
              /\ Settle(Range(mailbox), "Abandoned") /\ End(Range(mailbox), "Cancelled")
              /\ mailbox' = <<>> /\ status' = "Directive"

\* The handler answers and returns Next.Stop. A permanent child restarts inside the limit (SUP-10).
Exit == /\ status = "Running" /\ mailbox /= <<>> /\ UNCHANGED <<idle, halting, notices>> /\ ahead' = Less(ahead)
        /\ \/ Child = "Permanent" /\ restarts < MaxRestarts /\ restarts' = restarts + 1
              /\ Settle({Head(mailbox)}, "Value") /\ End({Head(mailbox)}, "Sent")
              /\ mailbox' = Tail(mailbox) /\ UNCHANGED status
           \/ (Child /= "Permanent" \/ restarts = MaxRestarts) /\ UNCHANGED restarts
              /\ res' = [a \in Asks |-> IF a = Head(mailbox) THEN "Value" ELSE IF a \in Range(mailbox) /\ res[a] = "Waiting" THEN "Abandoned" ELSE res[a]]
              /\ rep' = [a \in Asks |-> IF a = Head(mailbox) THEN "Sent" ELSE IF a \in Range(mailbox) THEN "Cancelled" ELSE rep[a]]
              /\ ends' = [a \in Asks |-> IF a \in Range(mailbox) THEN ends[a] + 1 ELSE ends[a]]
              /\ mailbox' = <<>> /\ status' = IF Child = "Permanent" THEN "Directive" ELSE "Requested"

\* Ref.stop: the request waits behind the messages that are in the mailbox now (LIF-1).
Request == /\ status = "Running" /\ ~halting /\ halting' = TRUE /\ ahead' = Len(mailbox)
           /\ UNCHANGED <<mailbox, idle, res, rep, ends, status, restarts, notices>>

Pending == Range(mailbox)
Halt == /\ status = "Running" /\ halting /\ ahead = 0 /\ status' = "Requested"
        /\ Settle(Pending, "Abandoned") /\ End(Pending, "Cancelled")
        /\ mailbox' = <<>> /\ UNCHANGED <<idle, restarts, halting, ahead, notices>>

\* One notice for the watcher, after the stop (LIF-2, LIF-5).
Notify == /\ status /= "Running" /\ notices = 0 /\ notices' = 1
          /\ UNCHANGED <<mailbox, idle, res, rep, ends, status, restarts, halting, ahead>>

Done == /\ idle = {} /\ mailbox = <<>> /\ UNCHANGED vars

Next == \/ \E a \in Asks : Ask(a) \/ Timeout(a)
        \/ Answer \/ Fail \/ Exit \/ Request \/ Halt \/ Notify \/ Done

Spec == Init /\ [][Next]_vars /\ WF_vars(Answer \/ Fail \/ Exit \/ Halt) /\ WF_vars(Notify) /\ \A a \in Asks : WF_vars(Ask(a)) /\ WF_vars(Timeout(a))

TypeOK == /\ mailbox \in Seq(Asks) /\ idle \subseteq Asks /\ restarts \in 0..MaxRestarts
          /\ status \in {"Running", "Directive", "InitFailed", "Requested"}
          /\ halting \in BOOLEAN /\ ahead \in 0..Capacity /\ notices \in 0..1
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

\* A notice comes only after a stop, and only once. A restart sends none (LIF-2, LIF-5).
NoticeAfterStop == notices = 1 => status /= "Running"

\* A temporary child never restarts, and a restart never goes beyond the limit (SUP-5, SUP-9).
TemporaryNeverRestarts == Child = "Temporary" => restarts = 0

AskGetsResult == \A a \in Asks : (a \notin idle) ~> (res[a] /= "Waiting")
ReplyEnds == \A a \in Asks : (rep[a] = "Open") ~> (rep[a] \in {"Sent", "Cancelled"})
\* A stop request ends the actor only after the messages that were ahead of it (LIF-1).
HaltWaitsForEarlier == [][Halt => ahead = 0]_vars

StopIsNoticed == (status /= "Running") ~> (notices = 1)
=============================================================================

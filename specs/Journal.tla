------------------------------ MODULE Journal ------------------------------
\* One persistent actor with a hash-chained journal: append, acknowledgement, crash and replay (contracts PER-4 to PER-9, JRN-1 to JRN-9).
\* A command is stored in three steps: Write (into the file cache), Sync (durable), Apply (into the state). Then the caller gets the ack.
\* A crash loses the state and the cache. It can leave a torn record, or a complete record that was never synced.
\* A hash is a tuple, so two records with different input never have the same hash. Without the key nobody can make a valid hash.
\* A command that the caller retries after a lost ack is stored again: a durable event can be in the journal twice.
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS MaxEvents, MaxCrashes, AllowTamper
ASSUME MaxEvents \in Nat \ {0} /\ MaxCrashes \in Nat /\ AllowTamper \in BOOLEAN

VARIABLES disk, cache, mode, phase, state, snapshot, acked, times, next, crashes, tampered
vars == <<disk, cache, mode, phase, state, snapshot, acked, times, next, crashes, tampered>>

Payloads == 1..MaxEvents
Range(s) == {s[i] : i \in DOMAIN s}
Genesis == <<"G">>
Hash(prev, n, payload) == <<"H", prev, n, payload>>
Rec(prev, n, payload) == [n |-> n, prev |-> prev, payload |-> payload, hash |-> Hash(prev, n, payload)]
Torn == [n |-> 0, prev |-> <<"T">>, payload |-> 0, hash |-> <<"T">>]
Body(s) == IF s /= <<>> /\ s[Len(s)] = Torn THEN SubSeq(s, 1, Len(s) - 1) ELSE s
HeadHash(s) == IF s = <<>> THEN Genesis ELSE s[Len(s)].hash
Payloaded(s) == [i \in DOMAIN s |-> s[i].payload]
IsPrefix(a, b) == Len(a) <= Len(b) /\ \A i \in DOMAIN a : a[i] = b[i]
RemoveAt(s, i) == SubSeq(s, 1, i - 1) \o SubSeq(s, i + 1, Len(s))

\* A record is valid when its number and its link to the record before it are right, and its hash matches its input.
RecOk(s, i) == LET r == s[i] IN
    /\ r.n = i /\ r.prev = IF i = 1 THEN Genesis ELSE s[i - 1].hash
    /\ r.hash = Hash(r.prev, r.n, r.payload)

Verified(s) == \A i \in DOMAIN s : RecOk(s, i)

Init == /\ disk = <<>> /\ cache = <<>> /\ mode = "Running" /\ phase = "Idle" /\ state = <<>> /\ snapshot = <<>>
        /\ acked = {} /\ times = [e \in Payloads |-> 0] /\ next = 1 /\ crashes = 0 /\ tampered = FALSE

Write == /\ mode = "Running" /\ phase = "Idle" /\ next <= MaxEvents
         /\ cache' = <<Rec(HeadHash(disk), Len(disk) + 1, next)>> /\ phase' = "Written"
         /\ UNCHANGED <<disk, mode, state, snapshot, acked, times, next, crashes, tampered>>

Sync == /\ mode = "Running" /\ phase = "Written"
        /\ disk' = Append(disk, Head(cache)) /\ cache' = <<>> /\ phase' = "Synced"
        /\ UNCHANGED <<mode, state, snapshot, acked, times, next, crashes, tampered>>

Apply == /\ mode = "Running" /\ phase = "Synced"
         /\ state' = Append(state, disk[Len(disk)].payload) /\ phase' = "Applied"
         /\ times' = [times EXCEPT ![disk[Len(disk)].payload] = @ + 1]
         /\ UNCHANGED <<disk, cache, mode, snapshot, acked, next, crashes, tampered>>

Ack == /\ mode = "Running" /\ phase = "Applied"
       /\ acked' = acked \cup {next} /\ next' = next + 1 /\ phase' = "Idle"
       /\ UNCHANGED <<disk, cache, mode, state, snapshot, times, crashes, tampered>>

\* A snapshot holds the state after the events that are durable and applied. It is a durable cache of the journal.
TakeSnapshot == /\ mode = "Running" /\ phase = "Idle" /\ state /= <<>> /\ snapshot' = state
                /\ UNCHANGED <<disk, cache, mode, phase, state, acked, times, next, crashes, tampered>>

\* A crash keeps the disk. The cache is lost, or half written (torn), or written complete without a sync.
Crash == /\ crashes < MaxCrashes /\ mode \in {"Running", "Recovering"}
         /\ mode' = "Crashed" /\ crashes' = crashes + 1 /\ state' = <<>> /\ phase' = "Idle" /\ cache' = <<>>
         /\ times' = [e \in Payloads |-> 0]
         /\ \/ UNCHANGED disk
            \/ cache /= <<>> /\ disk' = Append(disk, Torn)
            \/ cache /= <<>> /\ disk' = Append(disk, Head(cache))
         /\ UNCHANGED <<snapshot, acked, next, tampered>>

\* Recovery drops a torn record at the end, and loads the snapshot. The snapshot events count as delivered to the state.
Recover == /\ mode = "Crashed"
           /\ mode' = "Recovering" /\ disk' = Body(disk) /\ state' = snapshot
           /\ times' = [e \in Payloads |-> times[e] + Cardinality({i \in DOMAIN snapshot : snapshot[i] = e})]
           /\ UNCHANGED <<cache, phase, snapshot, acked, next, crashes, tampered>>

\* Replay reads the next record after the snapshot, checks it, and applies it. A bad record stops the recovery.
Replay == /\ mode = "Recovering" /\ Len(state) < Len(disk)
          /\ LET i == Len(state) + 1 IN
             \/ /\ RecOk(disk, i) /\ state' = Append(state, disk[i].payload) /\ UNCHANGED mode
                /\ times' = [times EXCEPT ![disk[i].payload] = @ + 1]
             \/ /\ ~RecOk(disk, i) /\ mode' = "Corrupt" /\ UNCHANGED <<state, times>>
          /\ UNCHANGED <<disk, cache, phase, snapshot, acked, next, crashes, tampered>>

\* A snapshot that is newer than the journal cannot come from this journal. Recovery stops.
SnapshotAhead == /\ mode = "Recovering" /\ Len(state) > Len(disk) /\ mode' = "Corrupt"
                 /\ UNCHANGED <<disk, cache, phase, state, snapshot, acked, times, next, crashes, tampered>>

Resume == /\ mode = "Recovering" /\ Len(state) = Len(disk) /\ mode' = "Running"
          /\ UNCHANGED <<disk, cache, phase, state, snapshot, acked, times, next, crashes, tampered>>

\* Someone changes or removes a record inside the journal. Nobody can make a valid hash, so the record stays as it is.
Tamper == /\ AllowTamper /\ ~tampered /\ phase = "Idle" /\ mode \in {"Running", "Crashed"} /\ Len(Body(disk)) > 0
          /\ \E i \in 1..Len(Body(disk)) :
             \/ disk' = [disk EXCEPT ![i].payload = 0]
             \/ i < Len(Body(disk)) /\ disk' = RemoveAt(disk, i)
          /\ tampered' = TRUE
          /\ UNCHANGED <<cache, mode, phase, state, snapshot, acked, times, next, crashes>>

Finished == mode = "Corrupt" \/ (mode = "Running" /\ phase = "Idle" /\ next > MaxEvents)
Done == Finished /\ UNCHANGED vars

Next == Write \/ Sync \/ Apply \/ Ack \/ TakeSnapshot \/ Crash \/ Recover \/ Replay \/ SnapshotAhead \/ Resume \/ Tamper \/ Done

Spec == Init /\ [][Next]_vars
        /\ WF_vars(Write) /\ WF_vars(Sync) /\ WF_vars(Apply) /\ WF_vars(Ack)
        /\ WF_vars(Recover) /\ WF_vars(Replay) /\ WF_vars(Resume)

TypeOK == /\ mode \in {"Running", "Crashed", "Recovering", "Corrupt"}
          /\ phase \in {"Idle", "Written", "Synced", "Applied"}
          /\ state \in Seq(0..MaxEvents) /\ snapshot \in Seq(Payloads) /\ acked \subseteq Payloads
          /\ times \in [Payloads -> Nat] /\ next \in 1..(MaxEvents + 1) /\ crashes \in 0..MaxCrashes
          /\ \A i \in DOMAIN disk : disk[i].payload \in 0..MaxEvents
          /\ Len(cache) <= 1

\* An event that the caller got an ack for is in the journal.
NoAckedLost == acked \subseteq Range(Payloaded(Body(disk)))

\* When the actor runs again, its state holds each acked event.
AckedSurviveRecovery == mode = "Running" => acked \subseteq Range(state)

\* When the actor is idle, its state holds every durable event, in journal order.
CaughtUp == mode = "Running" /\ phase = "Idle" => state = Payloaded(Body(disk))

\* The state, and so each replay, follows the journal order and starts at the first event after the snapshot.
AppliedIsPrefix == IsPrefix(state, Payloaded(Body(disk)))

\* A snapshot never holds an event that is not durable.
SnapshotIsDurablePrefix == IsPrefix(snapshot, Payloaded(Body(disk)))

\* A torn record is only at the end of the journal, and only after a crash.
TornOnlyAfterCrash == (disk /= <<>> /\ disk[Len(disk)] = Torn) => mode = "Crashed"

\* A change inside the journal breaks the chain, and an unchanged journal keeps the chain.
ChangeBreaksChain == tampered => ~Verified(Body(disk))
IntactKeepsChain == ~tampered => Verified(Body(disk))

\* A changed record is never delivered to the state, and recovery does not stop for an unchanged journal.
ChangedNeverReplayed == 0 \notin Range(state)
NoFalseAlarm == mode = "Corrupt" => tampered

\* A durable record never changes or disappears. Only a torn record at the end goes away.
AppendOnly == [][IsPrefix(Body(disk), disk')]_vars

\* An event that is durable reaches the state at least once. After a crash, the replay delivers it again.
AtLeastOnce == \A e \in Payloads : (e \in Range(Payloaded(disk))) ~> (times[e] >= 1)
=============================================================================

# Distributed Consensus with the Raft Protocol

## Core Safety Guarantees
Raft decomposes consensus into leader election, log replication, and safety so a replicated state machine remains linearizable across crash-recovery faults as long as a strict majority of nodes remain reachable.

## Quorum Math and Split-Brain Prevention
In a cluster of $N$ voting nodes, any two quorums of size $\lfloor N / 2 \rfloor + 1$ must overlap by at least one node.
- A 3-node cluster tolerates `1` node failure (quorum = `2`).
- A 5-node cluster tolerates `2` node failures (quorum = `3`).
- Even-sized clusters such as 4 nodes provide no extra fault tolerance over 3 nodes while increasing write latency, so production Raft deployments always use odd sizes (3, 5, or 7).

## Leader Election and Term Monotonicity
Nodes start as **Followers** with randomized election timeouts (typically `150ms–300ms`). If a follower receives no `AppendEntries` heartbeat before timeout, it increments `currentTerm`, transitions to **Candidate**, votes for itself, and broadcasts `RequestVote`.
- Candidates win only by receiving votes from a majority in that term.
- Higher `term` numbers always supersede stale leaders, fencing off partitioned nodes automatically.

## Log Replication and Linearizable Reads
All client writes route through the **Leader**, which appends the command locally, replicates via `AppendEntries` RPCs, and marks the entry **committed** once stored on a majority of followers.
For linearizable reads without stale data from a deposed leader, Raft uses either **ReadIndex** (confirming leadership via a heartbeat round before serving) or **Leader Leases** bounded by clock-drift guarantees.

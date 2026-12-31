# Graph Report - .  (2026-12-27)

## Corpus Check
- Corpus is ~843 words - fits in a single context window. You may not need a graph.

## Summary
- 9 nodes · 10 edges · 2 communities
- Extraction: 100% EXTRACTED · 0% INFERRED · 0% AMBIGUOUS
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Danger patterns & block messaging|Danger patterns & block messaging]]
- [[_COMMUNITY_Command parsing (ssh host  interface)|Command parsing (ssh host / interface)]]

## God Nodes (most connected - your core abstractions)
1. `classify()` - 3 edges
2. `sshHost()` - 2 edges
3. `iface()` - 2 edges
4. `GLOBAL` - 1 edges
5. `SCOPED` - 1 edges
6. `RECOVERY` - 1 edges
7. `Hit` - 1 edges

## Surprising Connections (you probably didn't know these)
- None detected - all connections are within the same source files.

## Import Cycles
- None detected.

## Communities (2 total, 0 thin omitted)

### Community 0 - "Danger patterns & block messaging"
Cohesion: 0.33
Nodes (4): GLOBAL, Hit, RECOVERY, SCOPED

### Community 1 - "Command parsing (ssh host / interface)"
Cohesion: 0.67
Nodes (3): classify(), iface(), sshHost()

## Knowledge Gaps
- **4 isolated node(s):** `GLOBAL`, `SCOPED`, `RECOVERY`, `Hit`
  These have ≤1 connection - possible missing edges or undocumented components.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `classify()` connect `Command parsing (ssh host / interface)` to `Danger patterns & block messaging`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **What connects `GLOBAL`, `SCOPED`, `RECOVERY` to the rest of the system?**
  _4 weakly-connected nodes found - possible documentation gaps or missing edges._
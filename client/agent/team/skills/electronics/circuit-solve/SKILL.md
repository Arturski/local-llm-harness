---
name: circuit-solve
description: Find node voltages, branch currents and power in a DC network of resistors, voltage sources and current sources by writing a netlist and solving it. Use for any circuit with more than two resistors, a current source or two sources, and to verify a hand calculation.
---

# Solve a DC circuit

1. Name the nodes. Ground is `0`. Every point where parts meet is one node; parts joined by a plain wire share a node.
2. Write `circuit.txt`, one part per line (or use the netlist you were given, if it has this format):
   ```
   V1 in 0 12      # voltage source: the first node is 12 V above the second
   R1 in a 1k
   R2 a 0 2k2
   I1 a 0 2m       # current source: 2 mA flows from the first node through the source to the second
   ```
   So `I1 a 0 2m` takes 2 mA out of node a, and `I1 0 a 2m` pushes 2 mA into node a. Values take SI prefixes (`4k7`, `500u`, `2m`); lower-case `m` is milli.
3. Check the netlist against the description before solving: count the parts, and for each node list the parts that touch it. Two resistors between the same two nodes are in parallel; keep both lines.
4. Run `python3 scripts/dcsolve.py circuit.txt`. It prints every node voltage and, for every part, the voltage from its first to its second node, the current in that direction and the power (`--json` gives the same as JSON).
5. Check the output: the last line must say that the sources deliver what the resistors dissipate; the currents into each node add up to zero; without a current source no node lies outside the range of the source voltages.
6. If you also reasoned by hand, compare. When the two differ, look for a source direction or a missed parallel branch in the hand calculation, and for a wrong node name in the netlist. Do not answer until they agree.
7. Other questions use the same solver:
   - power in one part: read its `watts` column (power = volts × amps);
   - resistance seen at a node: replace every voltage source by a 0 V source, drive 1 A into the node (`I9 0 node 1`); the node voltage in volts is the resistance in ohms;
   - effect of a load or a tolerance: change the line and run again.
8. Limits: DC and linear parts only. Treat an LED or diode as a voltage source of its forward voltage and check that the current flows in the forward direction. At DC a capacitor is an open circuit (leave it out) and an inductor is a wire.

Report the asked voltages, currents and powers with units, and say which netlist they come from.

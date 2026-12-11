---
name: circuit-calc
description: Compute circuit values with a library of named formulas that understands SI prefixes, and pick standard E-series component values. Use whenever a resistance, current, power, frequency, time, temperature or battery life has to be calculated or a component value chosen.
---

# Calculate with named formulas

1. Run `python3 scripts/ecalc.py list` to see every formula with its definition and inputs (`ecalc.py show NAME` for one). Pick the one whose definition matches the question. If none fits, write a short script; do not compute by hand.
2. Write down the inputs with their units. The script takes base units with SI prefixes: `4k7`, `100n`, `2.2u`, `10m`, `3.3V`, `20mA`, `2600mAh`, `5%`. Lower-case `m` is milli, upper-case `M` is mega. Check a doubtful value with `ecalc.py si 4k7 21u`.
3. Run it: `python3 scripts/ecalc.py calc led_resistor vs=5 vf=2.0 i=8m`. It prints the formula, the inputs as it understood them, and each result with its unit. Read the inputs line: microamps entered as milliamps is the most common error.
4. Choose a real part: `python3 scripts/ecalc.py nearest 375 E12` prints the nearest standard value, the next lower and the next higher. Resistors: E12 or E24 (E96 for 1% parts); capacitors: E6. Take the side that keeps the circuit inside its limit (the next higher resistor to stay under a current limit).
5. Compute again with the chosen value (`calc led_current vs=5 vf=2.0 r=390`) and report these results, not the ideal ones. If a window is required (current between two values, cutoff within 5%), check the recomputed result against it; if it misses, try the neighbouring value.
6. Conventions to check every time:
   - LED: the resistor sees supply minus forward voltage (of this colour, at this current) minus the drop of any switch or driver in series (`vdrop=`);
   - divider: anything connected to the output is a load in parallel with the lower resistor (`rload=`);
   - RC low-pass: cutoff = 1/(2·pi·R·C), not 1/(R·C); gain at a frequency comes from `rc_gain`, not from "20 dB per decade"; rise time 10 to 90% = 2.2·R·C;
   - regulator: dissipation = (Vin − Vout)·Iout + Vin·Iq, never dropout × current; then `junction_temp` with the ambient of the application, not 25 °C; for a heat sink use `heatsink`, which subtracts the junction-to-case and case-to-sink resistances;
   - battery: `duty_average` for the average over one cycle (times in seconds, every state listed, sleep included), then `battery_life` with `usable=` and `i_self=`; it prints hours, days and years;
   - ADC: one step = Vref / 2^bits; counts are whole numbers.
7. Sanity check: is the unit right, is the size believable (an indicator LED takes 1 to 20 mA, a pull-up 1 to 100 kΩ), would a prefix error make it 1000 times different? Verify one result a second way, for example power as V·I and as I²·R.
8. Report each value with its unit, the formula name, the chosen standard part and the recomputed result.
